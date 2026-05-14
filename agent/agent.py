import time
import uuid
import json
import os
from typing import Any, Callable, Dict, Optional,List
# 从不同的模块中导入所需的类
from agent.plan_agent import PlanAgent
from agent.action_planner import ActionPlanner
from agent.resume.agent_state import AgentState,AgentStatus
from harness.policy import PolicyEngine
from dataclasses import dataclass, asdict
from agent.resume import ResumeManager, ResumeStrategy
from agent.resume.strategy import decide_resume_strategy
from agent.execute_agent import ExecuteAgent
from agent.resume import FileRegistry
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
        print("[Planner] Creating stable full_plan...")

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

        
    
        
    