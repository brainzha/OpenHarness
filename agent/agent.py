import time
import uuid
import json
import os
# 从不同的模块中导入所需的类
from agent.planner import Planner
from agent.action_planner import ActionPlanner
from agent.resume.agent_state import AgentState
from harness.policy import PolicyEngine
from dataclasses import dataclass, asdict
from agent.resume import ResumeManager, ResumeMode, StepResult,InnerResult
from agent.resume import FileRegistry
class HarnessAgent:
    """
    HarnessAgent 核心执行器

     职责：
    1. 接收 Goal（用户目标）
    2. Planner 负责 Goal -> Step Plan
    3. ActionPlanner 负责 Step -> Executable Actions
    4. Policy 检查 Action 是否允许执行
    5. Sandbox 执行命令
    6. Resume 保存断点
    7. 调用 Sandbox 落地执行
    8. 保存 Memory 与 Checkpoint
    """
    def __init__(self, 
                 model, 
                 config, 
                 sandbox, 
                 memory,
                 resume_manager,
                 file_registry):
        # 初始化时接收模型、配置、沙箱和记忆组件
        self.model = model
        self.config = config
        self.sandbox = sandbox
        self.memory = memory
        self.agents_md = config.get("agents","")
        
        # 创建智能体的内部状态、规划器和策略引擎实例
        self.state = AgentState()
        self.policy = PolicyEngine(config)
        self.resume_manager = resume_manager
        self.state.goal = ""
        self.file_registry = file_registry
        # 战略层：Goal -> Step Plan
        self.planner = Planner(model)
        
        # 战术层：Step -> Actions
        self.action_planner = ActionPlanner()

    """
    =========================================================
    Resume 处理
    =========================================================
    """

    def _handle_resume(self, goal, decision):
        """
        根据 Resume 决策处理三种模式：
        1. FULL_RESUME
        2. PARTIAL_REPLAN
        3. HARD_RESET
        """

        if decision.mode == ResumeMode.FULL_RESUME:
            self.state = decision.state
            print(
                f"[Agent] FULL_RESUME from "
                f"step {self.state.current_step} / "
                f"{len(self.state.full_plan)}"
            )
            return

        if decision.mode == ResumeMode.PARTIAL_REPLAN:
            """
            注意：

            PARTIAL_REPLAN 时：
            必须重新让 Planner 生成：

            Step + file_paths

            而不是只生成 step
            """

            self.state = decision.state

            remaining_goal = (
                f"{goal} "
                f"(继续从步骤 {decision.resume_from_step})"
            )

            # 这里直接重新规划：
            # 新 steps 已经包含 file_paths
            new_steps = self.planner.create_plan(
                remaining_goal
            )

            self.state.full_plan = (
                self.state.full_plan[
                    :decision.resume_from_step
                ]
                + new_steps
            )

            self.state.current_step = (
                decision.resume_from_step
            )

            self.state.failed_steps.clear()

            self.resume_manager.save()

            print(
                f"[Agent] PARTIAL_REPLAN "
                f"from step "
                f"{decision.resume_from_step}"
            )
            return


        # HARD_RESET
        self.state = AgentState(
            goal=goal,
            session_id=str(uuid.uuid4())[:8],
            created_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
        )

        self.state.full_plan = self.planner.create_plan(goal)

        self.resume_manager.state = self.state

        self.memory.set_goal(goal)
        self.memory.set_summary(self.state.context_summary)

        self.resume_manager.save()

        print(
            f"[Agent] HARD_RESET: "
            f"{len(self.state.full_plan)} steps planned"
        )

    """
    =========================================================
    Plan 解析
    =========================================================
    """
    def _parse_full_plan(self, full_plan):
        """
        兼容三种情况：

        1. 原始 JSON 字符串
        2. 流式返回的字符串片段列表
        3. 已经是 Python List
        """

        if isinstance(full_plan, str):
            return json.loads(full_plan)

        if (
            isinstance(full_plan, list)
            and len(full_plan) > 0
            and isinstance(full_plan[0], str)
        ):
            return json.loads("".join(full_plan))

        return full_plan

    """
    =========================================================
    Plan 解析
    =========================================================
    """

    def _parse_full_plan(self, full_plan):
        """
        兼容三种情况：

        1. 原始 JSON 字符串
        2. 流式返回的字符串片段列表
        3. 已经是 Python List
        """

        if isinstance(full_plan, str):
            return json.loads(full_plan)

        if (
            isinstance(full_plan, list)
            and len(full_plan) > 0
            and isinstance(full_plan[0], str)
        ):
            return json.loads("".join(full_plan))

        return full_plan

    """
    =========================================================
    Step 执行
    =========================================================
    """
    def _execute_step(self, idx, step):
        """
        执行单个 Step（统一使用 StepResult）

        流程：
        1. Policy Check
        2. Resume Checkpoint
        3. 构造上下文
        4. 获取文件路径列表
        5. LLM 生成 files + commands
        6. file_output -> Typed Actions
        7. Sandbox 执行 Actions
        8. 更新 StepResult
        """

        step_id = str(step.get("id"))
        step_name = step.get("name", "")
        step_desc = step.get("description", "")

        print(f"\n========== Execute Step ==========")
        print(f"[Step] name={step_name} id {step_id}")

        # -----------------------------------
        # Step 级 Policy Check
        # -----------------------------------
        policy_action = {
            "type": "step",
            "description": step_desc,
            "step_id": step_id,
            "step_name": step_name
        }

        print(f"[Agent] policy check: {policy_action}")

        if not self.policy.check(policy_action, self.state):
            step_result = StepResult(
                                step_id=step_id,
                                tool="policy",
                                status="failed",
                                error=f"Step blocked _execute_step : {step_result}"
                            )
            self.state.failed_steps.append(step_result)
            return step_result
           
        print("[Policy] Passed")

        # -----------------------------------
        # Resume Checkpoint
        # -----------------------------------
        self.resume_manager.before_step(
            idx,
            {
                "step_id": step_id,
                "step_name": step_name
            }
        )

        file_paths = step.get(
            "file_paths",
            []
        )
        
        print(
            f"[Agent] stable file_paths: "
            f"{file_paths}"
        )

        if not file_paths:
            step_result = StepResult(
                step_id=step_id,
                tool="planner",
                status="skipped",
                output="No files"
            )

            self.state.completed_steps.append(
                step_result
            )

            self.state.current_step += 1

            return step_result
    
        # -----------------------------------
        # 遍历文件生成
        # -----------------------------------
        for file_path in file_paths:
            # ====================================
            # Skip existing file（关键）
            # ====================================
            if os.path.exists(file_path):
                print(
                    f"[Agent] skip existing file: "
                    f"{file_path}"
                )
                continue
            
            print(f"\n[Agent] generate file: {file_path}")

            workspace_tree = self.sandbox.get_workspace_tree()

            context = self._build_context(
                idx=idx,
                workspace_tree=workspace_tree
            )

            # LLM 输出：
            # {
            #   files: [],
            #   commands: [],
            #   summary: ""
            # }
            step_result = self._generate_and_apply_file(
                step=step,
                file_path=file_path,
                context=context
            )
            # 记录文件 hash
            self.file_registry.record(
                step=step,
                files=file_path
            )

            print(f"[Agent] step_result: {step_result}")

            if step_result.status == "failed":
                self.state.failed_steps.append(step_result)
                return step_result

        # -----------------------------------
        # Step Success
        # -----------------------------------
        step_result = StepResult(
            step_id=step_id,
            tool="step",
            status="success",
            output=f"Step completed: {step_name}"
        )

        self.state.completed_steps.append(step_result)
        self.state.current_step += 1

        print(f"[Agent] step success: {step_name}")

        return step_result

    def _build_context(self, idx, workspace_tree=""):
        """
        动态构建上下文（非常重要）

        包含：
        1. 项目规范（AGENTS.md）
        2. 用户目标（Goal）
        3. 已完成步骤
        4. 当前真实文件树（workspace tree）
        """
        print(f"[Agent] _build_context {workspace_tree}")
        print(f"[Agent] state.completed_steps {self.state.completed_steps}")
        
        completed_steps = (
            self.state.completed_steps
            if self.state.completed_steps
            else "无"
        )
        if workspace_tree:
            workspace = f"""
{workspace_tree}

请基于已有项目继续开发：
1. 不要重复创建已有文件
2. 不要重复实现已有逻辑
3. 每次只实现一个文件
4. 保持整体架构一致
"""
        else:
            workspace = """
当前为空项目
"""
        return f"""
    ## 项目规范（AGENTS.md）
    {self.agents_md}

    ## 项目目标（Goal）
    {self.state.goal}
    ## 已完成步骤（Completed Steps）

    ## 当前步骤（Step {idx + 1}）
    {completed_steps}
    ## 当前项目文件树（Workspace Tree）
    {workspace}
    """

    def _generate_and_apply_file(self,step, file_path,context):
        """
        生成单个文件内容并调用 Sandbox 写入
        """

        print(f"[Agent] Generating file: {file_path}")

        file_output = self.model.execute_task(
            task_description=(
                f"""
                请只生成以下文件：

                {file_path}

                严格返回 JSON：

                {{
                "files": [
                    {{
                    "path": "{file_path}",
                    "content": "完整文件内容"
                    }}
                ],
                "commands": [],
                "summary": "本次文件生成说明"
                }}

                禁止返回 path/content 单文件格式
                禁止 markdown
                禁止解释
                """
            ),
            context = context
        )

        print(f"[LLM] file_output: {file_output}")

        try:
            task_result = json.loads(file_output)
            print(f"[Agent] task_result {task_result}")
            # 编译成标准 Action
            actions = (
                self.action_planner
                .compile_task_result_to_actions(
                    task_result,
                    step
                )
            )
            print(f"[Agent] actions {actions}")
            result = InnerResult()
            result.returncode = 0
            result.stdout = f"actions {actions}"
            # Sandbox 执行
            for action in actions:
                print(f"[Agent] action {action}")
                result = self.sandbox.apply(action)

                if result.returncode != 0:
                    
                    return self._build_step_result(
                                    idx=step.get("id"),
                                    result=asdict(result)
                                )
                    
            return self._build_step_result(
                idx=step.get("id"),
                result=asdict(result)
            )

        except Exception as e:
            return self._build_step_result(
                idx=step.get("id"),
                result={
                        "returncode": 1,
                        "stdout": "",
                        "stderr": str(e)}
            )
             

    """
    =========================================================
    Result 构建
    =========================================================
    """

    def _build_step_result(self, idx, result):
        """
        统一构建 StepResult
        """

        is_success = (
            result.get("returncode", 1) == 0
            and "error" not in result.get("stderr", "").lower()
            and "Error" not in result.get("stdout", "")
        )

        step_result = StepResult(
            step_id=str(idx),
            tool="bash",
            status="success" if is_success else "failed",
            output=result.get("stdout", ""),
            error=(
                result.get("stderr", "")
                if not is_success else None
            ),
        )

        print(f"[Agent] step_result = {step_result}")

        return step_result
        
    def _execute_action(self, idx, action):
        """
        执行单个 Action
        """

        print(f"[Agent] check action: {action}")

        # 1. Policy Check
        if not self.policy.check(action, self.state):
            return StepResult(step_id=idx,tool = "", status= "failed",
                   error = f"Action blocked by policy: {action}")
          
        print("[Policy] Passed")

        # 2. Resume Checkpoint（执行前快照）
        self.resume_manager.before_step(
            idx,
            {"action": action}
        )

        # 3. 根据 Action 类型执行
        if action["type"] == "bash":
            result = self.sandbox.apply(action)

            if result.returncode != 0:
                return  StepResult( step_id=idx,
                                    tool="sandbox",
                                    status="failed",
                                    error=f"Step blocked by : {result.stderr}"
                                    )
               
            return StepResult(step_id=idx,tool = "sandbox", status= "success")
             
        
        return StepResult(step_id=idx,tool = "", status= "failed",
                   error = f"Unsupported action type: {action['type']}")
        
    def run(self, goal: str):
        # 1. 设置本次任务的目标
        self.state.goal = goal
        
        self.resume_manager = ResumeManager(goal=goal, auto_checkpoint=True)
        decision = self.resume_manager.initialize()
        print(f"Decision mode {decision.mode}")
        # Step 1：根据 Resume 策略恢复状态
        self._handle_resume(goal, decision)

        print(f"[Agent] full_plan = {self.state.full_plan}")

        # Step 2：解析 full_plan（兼容字符串 / JSON / list）
        full_plan = self._parse_full_plan(self.state.full_plan)

        # Step 3：逐步执行计划
        for idx, step in enumerate(full_plan):
            if idx < self.state.current_step:
                continue
            
            ## 1. ActionPlanner：将 Step 编译成可执行 Actions
            actions = self.action_planner.create_actions(step)
            
            print(f"[ActionPlanner] actions: {actions}")

            # 2. 执行多个 Action
            for action in actions:
                step_result = self._execute_action(idx, action)

                if step_result.status == "failed":
                    print(f"[Agent] failed: {step_result}")
                    self.state.failed_steps.append(step_result)
                    self.resume_manager.save()
                    return step_result
            print(f"[Agent] run step {step}")
            step_result = self._execute_step(idx, step)
            self.resume_manager.save()
            print(f"[Agent] _execute_step result {step_result}")
            
        print(f"[Agent] set_goal ")
        # Step 4：任务完成后保存 Memory
        self.memory.set_goal(goal)
        self.memory.set_summary(self.state.context_summary)

        return self.state.completed_steps