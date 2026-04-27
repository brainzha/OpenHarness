import time
import uuid
import json
# 从不同的模块中导入所需的类
from agent.planner import Planner
from agent.action_planner import ActionPlanner
from agent.resume.agent_state import AgentState
from harness.policy import PolicyEngine
from agent.resume import ResumeManager, ResumeMode, StepResult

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
    def __init__(self, model, config, sandbox, memory):
        # 初始化时接收模型、配置、沙箱和记忆组件
        self.model = model
        self.config = config
        self.sandbox = sandbox
        self.memory = memory
        self.agents_md = config.get("agents","")
        # 创建智能体的内部状态、规划器和策略引擎实例
        self.state = AgentState()
        self.policy = PolicyEngine(config)
        self.resume_manager: ResumeManager = None
        self.state.goal = ""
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
            self.state = decision.state

            remaining_goal = (
                f"{goal} (继续从步骤 {decision.resume_from_step})"
            )

            new_steps = self.planner.create_plan(remaining_goal)

            self.state.full_plan = (
                self.state.full_plan[:decision.resume_from_step]
                + new_steps
            )

            self.state.current_step = decision.resume_from_step
            self.state.failed_steps.clear()

            print(
                f"[Agent] PARTIAL_REPLAN: "
                f"{len(new_steps)} new steps "
                f"from step {decision.resume_from_step}"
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
        print(f"[Step] id={step_id}")
        print(f"[Step] name={step_name}")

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
            
            self.state.failed_steps.append(step_result)
            return StepResult(
                step_id=step_id,
                tool="policy",
                status="failed",
                error=f"Step blocked _execute_step : {step_result}"
            )
           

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

        # -----------------------------------
        # 构造上下文
        # -----------------------------------
        workspace_tree = self.sandbox.get_workspace_tree()

        context = self._build_context(
            idx=idx,
            workspace_tree=workspace_tree
        )

        # -----------------------------------
        # 获取文件路径
        # -----------------------------------
        file_paths = self._generate_file_paths(step, context)

        print(f"[Agent] file_paths: {file_paths}")

        if not file_paths:
            step_result = StepResult(step_id=step_id,
                        tool="planner",
                        status="skipped",
                        output="No files need generation"
                    )
            self.state.completed_steps.append(step_result)
            self.state.current_step += 1

            return step_result

        # -----------------------------------
        # 遍历文件生成
        # -----------------------------------
        for file_path in file_paths:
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
            task_result = self._generate_and_apply_file(
                idx=idx,
                file_path=file_path,
                context=context
            )

            print(f"[Agent] task_result: {task_result}")

            if task_result.get("status") == "failed":
                step_result = StepResult(
                    step_id=step_id,
                    tool="llm_generate",
                    status="failed",
                    error=task_result.get("error")
                )

                self.state.failed_steps.append(step_result)

                return step_result

            # -----------------------------------
            # file_output -> Typed Actions
            # -----------------------------------
            actions = self._compile_task_result_to_actions(
                task_result=task_result,
                step=step
            )

            print(f"[Agent] compiled actions: {actions}")

            # -----------------------------------
            # 执行 Actions（原子执行）
            # -----------------------------------
            for action in actions:
                print(f"[Agent] execute action: {action}")

                result = self.sandbox.apply(action)

                if result.get("returncode", 1) != 0:
                    step_result = StepResult(
                        step_id=step_id,
                        tool=action.get("type", "unknown"),
                        status="failed",
                        output=result.get("stdout"),
                        error=result.get("stderr")
                    )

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

    def compile_task_result_to_actions(task_result, step):
        """
        将 LLM 输出的 file_output
        转换成标准化 Typed Actions
        """

        actions = []

        # 1. 文件写入动作
        for file in task_result.get("files", []):
            actions.append({
                "type": "file_write",
                "path": file["path"],
                "content": file["content"],
                "step_id": step["id"],
                "step_name": step["name"]
            })

        # 2. bash 命令动作
        for command in task_result.get("commands", []):
            actions.append({
                "type": "bash",
                "command": command,
                "cwd": ".",
                "timeout": 300,
                "step_id": step["id"],
                "step_name": step["name"]
            })

        return actions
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
        
        completed_steps = (
            json.dumps(
                self.state.completed_steps,
                ensure_ascii=False,
                indent=2
            )
            if self.state.completed_steps
            else "无"
        )
        workspace = ""
        if workspace_tree:
            workspace = f"{workspace_tree}\
                请基于以上完整上下文继续开发,\
                不要重复创建已有文件，\
                不要重复实现已有逻辑，\
                不要一次性写完所有逻辑，每次实现一个文件，\
                保持整个项目架构一致。"
        else:
           workspace = "当前为空项目，只返回需要创建的文件路径列表，\
               并将文件放在./webapp目录下，不要输出content，只需要输出文件列表"
        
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

    def _generate_file_paths(self, step, context):
        """
        让 LLM 返回本步骤需要创建的文件路径列表
        """
    
        task_description=(
                f"任务：{step['description']}\n"
                f"只返回需要创建的文件路径列表，所有文件都放到"
                f"JSON数组格式"
            )
        print(f"generate file task {task_description}")
        llm_output = self.model.execute_task(
            task_description=task_description,
            context=context,
        )
    
        print(f"[LLM] file_paths raw: {llm_output}")

        return json.loads(llm_output)

    def _generate_and_apply_file(self, idx, file_path,context):
        """
        生成单个文件内容并调用 Sandbox 写入
        """

        print(f"[Agent] Generating file: {file_path}")

        file_output = self.model.execute_task(
            task_description=(
                f"只生成文件 {file_path} 的完整内容，"
                f"JSON 格式："
                f'{{"path":"{file_path}","content":"..."}}'
            ),
            context = context
        )

        print(f"[LLM] file_output: {file_output}")

        try:
            task_result = json.loads(file_output)
            print(f"[Agent] task_result {task_result}")
            result = self.sandbox.apply(task_result)

            return self._build_step_result(
                idx=idx,
                result=result
            )

        except Exception as e:
            return {
                "status": "failed",
                "error": str(e)
            }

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

        return {
            "status": step_result.status,
            "result": step_result
        }
        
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
                                    error=f"Step blocked by : {step_name} {result.stderr}"
                                    )
               
            return StepResult(step_id=idx,tool = "sandbox", status= "success")
             
        
        return StepResult(step_id=idx,tool = "", status= "failed",
                   error = f"Unsupported action type: {action['type']}")
        
    def compile_task_result_to_actions(task_result, step):
        """
        将 LLM 输出的 file_output
        转换成标准化 Typed Actions
        """

        actions = []

        # 1. 文件写入动作
        for file in task_result.get("files", []):
            actions.append({
                "type": "file_write",
                "path": file["path"],
                "content": file["content"],
                "step_id": step["id"],
                "step_name": step["name"]
            })

        # 2. bash 命令动作
        for command in task_result.get("commands", []):
            actions.append({
                "type": "bash",
                "command": command,
                "cwd": ".",
                "timeout": 300,
                "step_id": step["id"],
                "step_name": step["name"]
            })

        return actions
    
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
                result = self._execute_action(idx, action)

                if result.status == "failed":
                    print(f"[Agent] failed: {result}")
                    return result
            
            result = self._execute_step(idx, step)
            print(f"[Agent] _execute_step result {result}")
            # 若失败立即保存现场并退出
            if result["status"] == "failed":
                self.resume_manager.save()
                return result
        print(f"[Agent] set_goal ")
        # Step 4：任务完成后保存 Memory
        self.memory.set_goal(goal)
        self.memory.set_summary(self.state.context_summary)

        return self.state.completed_steps