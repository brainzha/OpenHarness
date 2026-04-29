import time
import uuid
import json
import os
from typing import Any, Callable, Dict, Optional,List
# 从不同的模块中导入所需的类
from agent.planner import Planner
from agent.action_planner import ActionPlanner
from agent.resume.agent_state import AgentState
from harness.policy import PolicyEngine
from dataclasses import dataclass, asdict
from agent.resume import ResumeManager, ResumeStrategy, StepResult,InnerResult
from agent.resume import FileRegistry
from agent.resume import StepStatus

from runtime.engine import ExecutionEngine

class HarnessAgent:
    """
    HarnessAgent（上层编排器）

    职责：
    -----------------------------------
    1. 接收用户 Goal
    2. 调用 Planner 生成 Stable Full Plan（仅一次）
    3. 调用 ActionPlanner 编译 Step -> Actions
    4. 将 Actions 交给 Runtime.ExecutionEngine 执行
    5. 管理 Resume / Recovery / State 持久化
    6. 管理 Policy 安全检查
    7. 不直接负责 Action 执行（下沉到 runtime）

    核心原则：
    -----------------------------------
    Agent = Orchestrator
    Runtime = Executor
    Resume = Recoverability
    """
    def __init__(
        self,
        model, 
        config, 
        sandbox, 
        memory,
        resume_manager,
        file_registry,
        workspace_path: str = "./workspace",
        ):
        self.model = model
        self.sandbox = sandbox
        self.workspace_path = workspace_path
        self.resume_manager = resume_manager
        self.file_registry = file_registry
        self.memory = memory
        self.agents_md = config.get("agents","")
         # LLM层
        self.planner = Planner(model)
        self.action_planner = ActionPlanner(model)
        
        # 状态管理
        self.state = AgentState()
        
        # Resume系统
        self.resume_manager = ResumeManager()
    
        # Policy系统
        self.policy = PolicyEngine(config or {})
        
        # Runtime核心执行引擎（新增）
        self.runtime = ExecutionEngine(
            sandbox=sandbox,
            policy=self.policy,
            resume_manager=self.resume_manager,
        )

    # =====================================================
    # 对外主入口
    # =====================================================

    def run(
            self,
            goal: str,
            resume_mode: ResumeStrategy = ResumeStrategy.AUTO,
        ) -> Dict[str, Any]:
        """
        主执行入口
        Flow：
        -----------------------------------
        Goal
          ↓
        Planner.create_plan()
          ↓
        ResumeManager.decide_resume_strategy()
          ↓
        for step:
            ActionPlanner.create_actions()
                ↓
            Runtime.execute(actions)
                ↓
            persist state
        """
        session_id = str(uuid.uuid4())
        self.state.session_id = session_id
        self.state.goal = goal
        self.state.started_at = time.time()

        print(f"\n========== HarnessAgent Start ==========")
        print(f"Session ID : {session_id}")
        print(f"Goal       : {goal}")
        print("========================================\n")
        
        try:
            # Step 1:
            # Stable Plan（只生成一次）
            full_plan = self._prepare_plan(goal)

            # Step 2:
            # Resume决策
            start_index = self._prepare_resume(
                goal=goal,
                full_plan=full_plan,
                resume_mode=resume_mode,
            )
            
            # Step 3:
            # 主循环（仅编排，不执行）
            results = self._run_steps(
                full_plan=full_plan,
                start_index=start_index,
            )
            
            self.state.finished_at = time.time()
            self.state.success = True

            return {
                "success": True,
                "session_id": session_id,
                "results": results,
                "state": self.state.to_dict(),
            }
        except Exception as e:
            self.state.success = False
            self.state.error = str(e)

            print(f"\n[HarnessAgent ERROR] {str(e)}\n")

            return {
                "success": False,
                "session_id": session_id,
                "error": str(e),
                "state": self.state.to_dict(),
            }
            
    
    def _prepare_plan(self, goal: str) -> List[Dict]:
        """
        Full Plan 只生成一次
        Resume 时复用
        """

        if self.state.full_plan:
            print("[Planner] Reuse existing full_plan")
            return self.state.full_plan

        print("[Planner] Creating stable full_plan...")

        full_plan = self.planner.create_plan(goal)

        self.state.full_plan = full_plan

        print(f"[Planner] full_plan generated ({len(full_plan)} steps)\n")

        return full_plan
    
    def _prepare_resume(
        self,
        goal: str,
        full_plan: List[Dict],
        resume_mode: ResumeStrategy,
    ) -> int:
        """
        ResumeManager 决定：
        - HARD RESET
        - SOFT RESUME
        - STEP REPAIR
        """

        strategy = self.resume_manager.decide_resume_strategy(
            goal=goal,
            full_plan=full_plan,
            mode=resume_mode,
        )

        print(f"[ResumeManager] strategy = {strategy.mode.name}")

        if strategy.mode == ResumeMode.HARD_RESET:
            self.state.current_step = 0
            return 0

        if strategy.mode == ResumeMode.SOFT_RESUME:
            self.state.current_step = strategy.resume_from_step
            return strategy.resume_from_step

        if strategy.mode == ResumeMode.STEP_REPAIR:
            self.state.current_step = strategy.resume_from_step
            return strategy.resume_from_step

        return 0
    
    def _run_steps(
        self,
        full_plan: List[Dict],
        start_index: int,
    ) -> List[Dict]:
        """
        Agent只负责：
        Step -> Actions

        Runtime负责：
        Actions -> ExecutionGraph -> DAG Execute
        """

        all_results = []

        for idx, step in enumerate(full_plan):
            if idx < start_index:
                continue

            print(f"\n========== STEP {idx + 1} ==========")
            print(f"Step : {step}")
            print("====================================\n")

            # Step -> Actions
            actions = self.action_planner.create_actions(step)

            print(f"[ActionPlanner] actions count = {len(actions)}")

            # Runtime 执行（核心）
            runtime_result = self.runtime.execute(
                step_index=idx,
                step=step,
                actions=actions,
                agent_state=self.state,
            )

            # 更新状态
            self.state.current_step = idx + 1

            step_result = StepResult(
                step_index=idx,
                step_name=step.get("title", f"step_{idx}"),
                status=(
                    StepStatus.SUCCESS
                    if runtime_result.success
                    else StepStatus.FAILED
                ),
                result=runtime_result.to_dict(),
            )

            # 持久化
            self.resume_manager.save_step_result(step_result)

            all_results.append(step_result.to_dict())

            # fail-fast
            if not runtime_result.success:
                raise Exception(
                    f"Step {idx} failed: {runtime_result.error}"
                )

        return all_results
    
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
        
    