import time
import uuid
import json
import os
from typing import Any, Callable, Dict, Optional,List
# 从不同的模块中导入所需的类
from agent.plan_agent import PlanAgent
from agent.action_planner import ActionPlanner
from agent.resume import AgentState,AgentStatus
from harness.policy import PolicyEngine
from dataclasses import dataclass, asdict
from agent.resume import ResumeManager, ResumeStrategy
from agent.resume.strategy import decide_resume_strategy
from agent.execute_agent import ExecuteAgent
from agent.resume import FileRegistry
from agent.repair_agent import RepairAgent
from runtime.compiler.graph_compiler import (
    GraphCompiler
)

from runtime.engine import ExecutionEngine,ExecutionResult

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
        workspace_root: str = "./workspace",
        ):
        self.model = model
        self.sandbox = sandbox
        self.workspace_root = workspace_root
        self.resume_manager = resume_manager
        self.file_registry = file_registry
        self.memory = memory
        self.agents_md = config.get("agents","")
         # LLM层
        self.planner = PlanAgent(model = model, config=config)
        self.action_planner = ActionPlanner(model)
        self.execute_agent = ExecuteAgent(model=model,agents_md=self.agents_md)
        # 状态管理
        if self.resume_manager is None:
            self.resume_manager = ResumeManager()

        # AgentState 不要新建，先从 resume_manager 拿
        self.state = self.resume_manager.state
        
        # Policy系统
        self.policy_engine = PolicyEngine(config or {})
        
        #将full plan编译成graph
        self.graph_compiler = GraphCompiler()
        # Runtime核心执行引擎（新增）
        self.runtime = ExecutionEngine(
            execute_agent=self.execute_agent,
            resume_manager=resume_manager,
            graph_compiler=None,
            sandbox=self.sandbox,
            policy_engine=self.policy_engine
        )
        
        

    # =====================================================
    # 对外主入口
    # =====================================================
    def run(self,
            goal: str,
            resume_mode: ResumeStrategy = ResumeStrategy.AUTO,
        ) -> Dict[str, Any]:
            
        state = self.resume_manager.load()
        print(f"[Agent] resume mode {resume_mode}")
        if state is None:
            now = time.strftime("%Y-%m-%dT%H:%M:%S")

            state = AgentState(
                goal=goal,
                session_id=str(uuid.uuid4()),
                created_at=now,
                updated_at=now,
            )

        self.state = state
        self.resume_manager.state = state

        print("\n========== HarnessAgent Start ==========")
        print(f"Session ID : {state.session_id}")
        # print(f"Goal       : {state.goal}")
        print(f"Status     : {state.status.value}")
        print("========================================\n")

        try:
            # 1. Resume 决策：只调整 runtime state，不强制 save
            print("=================_prepare_resume=======================\n")
            state,decision = self._prepare_resume(
                goal=goal,
                resume_mode=resume_mode,
            )

            self.state = state
            self.resume_manager.state = state
            print(f"[Agent]decision {decision.mode}")
            if decision.mode == ResumeStrategy.NOOP:
                return {
                    "success": True,
                    "session_id": state.session_id,
                    "message": decision.reason,
                    "state": state.to_dict(),
                    "result": state.last_output,
                }
            # 2. Stable Plan：已有 full_plan 则复用
            
            print(f"=================_prepare_plan =======================\n")
            full_plan = self._prepare_plan(goal = goal,
                                           decision = decision)
            
            # 3. 编译graph
            print("=================graph_compiler=======================\n")
            graph = self.graph_compiler.compile(full_plan=full_plan)
            graph.describe()
            # 3. Runtime 执行
            print("=================execute_plan=======================\n")
             
            runtime_result = self.runtime.execute_plan(
                graph=graph
            )

            # 4. Finalize
            now = time.strftime("%Y-%m-%dT%H:%M:%S")
            state.success = bool(runtime_result.success)
            print(f"[Agent]runtime {runtime_result.to_dict()}\n state.success {state.success}")
            state.finished_at = now
            state.updated_at = now
            state.last_output = (
                runtime_result.to_dict()
                if hasattr(runtime_result, "to_dict")
                else runtime_result
            )
            state.last_error = getattr(runtime_result, "error", None)

            state.status = (
                AgentStatus.COMPLETED
                if runtime_result.success
                else AgentStatus.FAILED
            )
            self.resume_manager.state = state
            self.resume_manager.save()

            return {
                "success": state.success,
                "session_id": state.session_id,
                "result": state.last_output,
                "state": state.to_dict(),
            }

        except Exception as e:
            now = time.strftime("%Y-%m-%dT%H:%M:%S")

            state.success = False
            state.status = AgentStatus.FAILED
            state.last_error = str(e)
            state.finished_at = now
            state.updated_at = now

            self.resume_manager.save()

            print(f"\n[HarnessAgent ERROR] {e}\n")

            return {
                "success": False,
                "session_id": state.session_id,
                "error": str(e),
                "state": state.to_dict(),
            }
    
    def _run_feedback_repair(
        self,
        feedback: str,
    ) -> Dict[str, Any]:
        """
        用户体验修复入口。

        使用场景：
        - 用户觉得 UI 不好看
        - 用户觉得交互不符合预期
        - 用户反馈某个功能体验不好
        - 不需要重新 full_plan
        - 不需要 HARD_RESET
        """

        state = self.resume_manager.load()

        if state is None:
            now = time.strftime("%Y-%m-%dT%H:%M:%S")
            state = AgentState(
                goal=feedback,
                session_id=str(uuid.uuid4()),
                created_at=now,
                updated_at=now,
            )

        self.state = state
        self.resume_manager.state = state

        print("\n========== Feedback Repair Start ==========")
        print(f"Session ID : {state.session_id}")
        print(f"Feedback   : {feedback}")
        print("==========================================\n")

        try:
            state.status = AgentStatus.RUNNING
            state.updated_at = time.strftime("%Y-%m-%dT%H:%M:%S")
            self.resume_manager.save()

            repair_context = self._build_feedback_repair_context(
                state=state,
                feedback=feedback,
            )

            repair_action = self.execute_agent.generate_feedback_repair(
                feedback=feedback,
                context=repair_context,
            )

            if not repair_action:
                raise RuntimeError("ExecuteAgent did not return feedback repair action")

            print(f"[FeedbackRepair] action = {repair_action}")

            result = self.sandbox.apply(repair_action)

            normalized = self._normalize_repair_result(result)

            if not normalized["success"]:
                state.success = False
                state.status = AgentStatus.FAILED
                state.last_error = normalized["error"]
                state.last_output = normalized
                state.updated_at = time.strftime("%Y-%m-%dT%H:%M:%S")
                self.resume_manager.save()

                return {
                    "success": False,
                    "session_id": state.session_id,
                    "mode": "feedback_repair",
                    "error": normalized["error"],
                    "result": normalized,
                    "state": state.to_dict(),
                }

            verify_result = self._verify_after_feedback_repair()

            state.success = bool(verify_result.get("success", True))
            state.status = (
                AgentStatus.COMPLETED
                if state.success
                else AgentStatus.FAILED
            )
            state.last_output = {
                "repair": normalized,
                "verify": verify_result,
            }
            state.last_error = None if state.success else verify_result.get("error")
            state.updated_at = time.strftime("%Y-%m-%dT%H:%M:%S")
            state.finished_at = state.updated_at

            self.resume_manager.save()

            return {
                "success": state.success,
                "session_id": state.session_id,
                "mode": "feedback_repair",
                "result": state.last_output,
                "state": state.to_dict(),
            }

        except Exception as e:
            now = time.strftime("%Y-%m-%dT%H:%M:%S")

            state.success = False
            state.status = AgentStatus.FAILED
            state.last_error = str(e)
            state.updated_at = now
            state.finished_at = now

            self.resume_manager.save()

            print(f"\n[FeedbackRepair ERROR] {e}\n")

            return {
                "success": False,
                "session_id": state.session_id,
                "mode": "feedback_repair",
                "error": str(e),
                "state": state.to_dict(),
            }
            
    def _build_feedback_repair_context(
        self,
        state: AgentState,
        feedback: str,
    ) -> Dict[str, Any]:
        """
        构造用户体验修复上下文。

        这里不要重新 plan。
        只给 ExecuteAgent 足够的信息，让它做小范围 UX patch。
        """

        recent_files = []

        if self.file_registry:
            try:
                recent_files = self.file_registry.list_files()
            except Exception:
                recent_files = []

        return {
            "mode": "feedback_repair",
            "feedback": feedback,
            "goal": state.goal,
            "session_id": state.session_id,
            "workspace_root": self.workspace_root,
            "last_output": state.last_output,
            "last_error": state.last_error,
            "recent_files": recent_files,
            "constraints": [
                "这是用户体验修复，不要重新创建项目",
                "不要重新生成 full_plan",
                "不要删除已有功能",
                "优先修改 UI、样式、交互、文案、布局",
                "保持现有 TypeScript 类型安全",
                "保持已有组件 API 稳定",
                "只修改必要文件",
                "修复后需要能通过构建",
            ],
        }
        
    def _verify_after_feedback_repair(self) -> Dict[str, Any]:
        """
        用户体验修复后的验证。

        先简单处理：
        - 如果是前端项目，跑 npm build
        - 后续可以改成从 state / project profile 中拿 verify command
        """

        command = "npm run build"
        cwd = self.workspace_root

        action = {
            "type": "bash",
            "command": command,
            "cwd": cwd,
        }

        print(f"[FeedbackRepair] verify: {command} cwd={cwd}")

        result = self.sandbox.apply(action)
        normalized = self._normalize_repair_result(result)

        return {
            "success": normalized["success"],
            "command": command,
            "cwd": cwd,
            "stdout": normalized.get("stdout", ""),
            "stderr": normalized.get("stderr", ""),
            "error": normalized.get("error", ""),
        }
    
    def _normalize_repair_result(
        self,
        result: Any,
    ) -> Dict[str, Any]:
        """
        兼容 Sandbox 返回 dict / InnerResult / 其他对象。
        """

        if result is None:
            return {
                "success": False,
                "error": "Sandbox returned None",
                "raw": None,
            }

        if isinstance(result, dict):
            success = bool(
                result.get("success")
                or result.get("ok")
                or result.get("returncode") == 0
            )

            return {
                "success": success,
                "stdout": result.get("stdout", ""),
                "stderr": result.get("stderr", ""),
                "error": result.get("error") or result.get("stderr") or "",
                "raw": result,
            }

        if hasattr(result, "success"):
            return {
                "success": bool(result.success),
                "stdout": getattr(result, "stdout", ""),
                "stderr": getattr(result, "stderr", ""),
                "error": getattr(result, "error", None)
                or getattr(result, "stderr", ""),
                "raw": result.to_dict() if hasattr(result, "to_dict") else str(result),
            }

        return {
            "success": False,
            "error": f"Unknown sandbox result type: {type(result)}",
            "raw": str(result),
        }
    
    def _prepare_plan(
            self,
            goal: str,
            decision: ResumeStrategy,
        ) -> Dict:

        should_replan = (
            decision.mode == ResumeStrategy.HARD_RESET
            or decision.mode == ResumeStrategy.PARTIAL_REPLAN
            or self.resume_manager.state.goal != goal
            or not self.state.full_plan
        )
        print(f"[Agent]decision.mode {decision.mode}")
       
        if not should_replan:
            print("[Planner] Reuse existing full_plan")
            return self.state.full_plan
        self.state.node_runtime.clear()
        print(f"[Planner] Creating stable full_plan...")

        full_plan = self.planner.create_plan(goal)

        self.state.goal = goal
        self.state.full_plan = full_plan
        self.state.plan_frozen = True
        self.state.plan_version += 1
        self.state.updated_at = time.strftime("%Y-%m-%dT%H:%M:%S")

        # replan 时清空旧 runtime
        self.state.current_node = ""
        self.state.node_results.clear()
        self.state.retry_count = 0
        self.state.last_output = None
        self.state.last_error = None
        self.state.success = False
        # print(f"[Agent] resume {self.resume_manager.state.full_plan}")
        self.resume_manager.state = self.state
        self.resume_manager.save()

        return full_plan
    
    
    def _prepare_resume(
            self,
            goal: str,
            resume_mode: ResumeStrategy,
        ) -> AgentState:

        decision = decide_resume_strategy(
            goal=goal
        )

        print(f"[Agent] resume strategy = {decision.mode.name}")

        state = decision.state or self.state

        if state is None:
            state = AgentState(goal=goal)

        self.state = state
        self.resume_manager.state = state

        dirty = False
        print(f"[Agent]_prepare_resume decision mode {decision.mode}")
        if decision.mode == ResumeStrategy.HARD_RESET:
            if state.current_node:
                state.current_node = ""
                dirty = True

            if state.node_results:
                state.node_results.clear()
                dirty = True

            if state.retry_count != 0:
                state.retry_count = 0
                dirty = True

            if state.last_output is not None:
                state.last_output = None
                dirty = True

            if state.last_error is not None:
                state.last_error = None
                dirty = True

            if state.status != AgentStatus.IDLE:
                state.status = AgentStatus.IDLE
                dirty = True

            if state.success:
                state.success = False
                dirty = True

            if state.goal != goal:
                state.goal = goal
                state.full_plan = {}
                state.plan_hash = ""
                state.plan_frozen = False
                dirty = True

        elif decision.mode in (
            ResumeStrategy.FULL_RESUME,
            ResumeStrategy.PARTIAL_REPLAN,
        ):
            if state.status != AgentStatus.RUNNING:
                state.status = AgentStatus.RUNNING
                dirty = True

        if dirty:
            state.updated_at = time.strftime("%Y-%m-%dT%H:%M:%S")
            self.resume_manager.save()

        return state,decision
    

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

        
    
        
    