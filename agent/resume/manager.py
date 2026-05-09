# =========================================================
# resume/manager.py
# =========================================================

"""
Production-grade Resume Manager

职责：
------------------------------------------------
1. Runtime State Persistence
2. Resume Strategy
3. Crash Recovery
4. Runtime Snapshot
5. Checkpoint Lifecycle
6. Graph Runtime Recovery

设计原则：
------------------------------------------------
- AgentState 是唯一真相源（SSOT）
- ResumeManager 不负责业务逻辑
- Runtime / Agent / Planner 解耦
- 所有持久化统一收口
"""

import time
import uuid

from typing import (
    Dict,
    Optional,
    Any,
)

from .agent_state import (
    AgentState,
    AgentStatus,
    NodeResult,
    NodeStatus,
)

from .checkpoint import (
    delete_checkpoint,
    has_checkpoint,
    load_state_from_checkpoint,
    save_checkpoint,
)

from .snapshot import (
    RuntimeSnapshot,
    save_snapshot,
    load_snapshot,
    capture_env_state,
)

from .recovery import (
    recover_from_crash,
)

from .strategy import (
    ResumeStrategy,
    ResumeDecision,
    decide_resume_strategy,
)


class ResumeManager:

    # =====================================================
    # INIT
    # =====================================================

    def __init__(
        self,
        goal: str = "",
        auto_checkpoint: bool = True,
    ):

        self.goal = goal

        self.auto_checkpoint = (
            auto_checkpoint
        )

        self.state: Optional[
            AgentState
        ] = None

        self._decision: Optional[
            ResumeDecision
        ] = None

    # =====================================================
    # INITIALIZE
    # =====================================================

    def initialize(self) -> ResumeDecision:
        """
        Agent 启动入口

        返回：
        - FULL_RESUME
        - PARTIAL_REPLAN
        - HARD_RESET
        """

        decision = (
            decide_resume_strategy(
                goal=self.goal
            )
        )

        self._decision = decision

        # -------------------------------------------------
        # RESUME
        # -------------------------------------------------

        if decision.mode in (

            ResumeStrategy.FULL_RESUME,

            ResumeStrategy.PARTIAL_REPLAN,
        ):

            self.state = decision.state

            print(
                "[ResumeManager] "
                "resume existing state"
            )

        # -------------------------------------------------
        # FRESH START
        # -------------------------------------------------

        else:

            self.state = (
                self._create_fresh_state()
            )

            print(
                "[ResumeManager] "
                "fresh state created"
            )

        return decision

    # =====================================================
    # CREATE STATE
    # =====================================================

    def _create_fresh_state(
        self,
    ) -> AgentState:

        now = time.strftime(
            "%Y-%m-%dT%H:%M:%S"
        )

        return AgentState(

            goal=self.goal,

            status=AgentStatus.IDLE,

            session_id=str(
                uuid.uuid4()
            )[:8],

            created_at=now,

            updated_at=now,
        )

    # =====================================================
    # LOAD
    # =====================================================

    def load(self) -> Optional[AgentState]:

        return load_state_from_checkpoint()

    # =====================================================
    # SAVE
    # =====================================================

    def save(
        self,
        metadata: Optional[
            Dict
        ] = None,
    ):
        """
        统一持久化入口
        """

        if self.state is None:
            return

        self.state.updated_at = (
            time.strftime(
                "%Y-%m-%dT%H:%M:%S"
            )
        )

        save_checkpoint(
            state=self.state,
            extra_metadata=metadata,
        )

    # =====================================================
    # SAVE PLAN
    # =====================================================

    def save_plan(
        self,
        full_plan: Dict,
    ):
        """
        Planner 完成后调用
        """

        if self.state is None:
            return

        self.state.full_plan = (
            full_plan
        )

        self.save()

    # =====================================================
    # UPDATE NODE
    # =====================================================

    def update_node_result(
        self,
        node_id: str,
        status: NodeStatus,
        result: Any = None,
        error: Optional[str] = None,
    ):
        """
        Runtime 每个 node 执行后调用
        """

        if self.state is None:
            return

        existing = (
            self.state.node_results.get(
                node_id
            )
        )

        retry_count = (
            existing.retry_count + 1
            if existing
            else 0
        )

        node_result = NodeResult(

            node_id=node_id,

            status=status,

            result=result,

            error=error,

            retry_count=retry_count,

            finished_at=time.strftime(
                "%Y-%m-%dT%H:%M:%S"
            ),
        )

        self.state.node_results[
            node_id
        ] = node_result

        self.state.current_node = (
            node_id
        )

        # -------------------------------------------------
        # GLOBAL STATUS
        # -------------------------------------------------

        if status == NodeStatus.FAILED:

            self.state.status = (
                AgentStatus.REPAIR
            )

            self.state.last_error = (
                error
            )

        else:

            self.state.status = (
                AgentStatus.RUNNING
            )

        # auto save
        if self.auto_checkpoint:
            self.save()

    # =====================================================
    # COMPLETE
    # =====================================================

    def mark_completed(self):

        if self.state is None:
            return

        self.state.status = (
            AgentStatus.COMPLETED
        )

        self.state.success = True

        self.state.finished_at = (
            time.strftime(
                "%Y-%m-%dT%H:%M:%S"
            )
        )

        self.save()

    # =====================================================
    # FAIL
    # =====================================================

    def mark_failed(
        self,
        error: str,
    ):

        if self.state is None:
            return

        self.state.status = (
            AgentStatus.FAILED
        )

        self.state.success = False

        self.state.last_error = (
            error
        )

        self.save()

    # =====================================================
    # SNAPSHOT
    # =====================================================

    def create_snapshot(
        self,
        node_id: str,
    ) -> RuntimeSnapshot:

        snap = RuntimeSnapshot(

            step_id=node_id,

            session_id=(
                self.state.session_id
                if self.state
                else ""
            ),
        )

        snap.set_env_state(
            capture_env_state()
        )

        return snap

    def save_snapshot(
        self,
        snapshot: RuntimeSnapshot,
    ):

        save_snapshot(snapshot)

    # =====================================================
    # CRASH RECOVERY
    # =====================================================

    def try_crash_recovery(
        self,
    ) -> Optional[AgentState]:

        state = recover_from_crash()

        if state:

            self.state = state

            print(
                "[ResumeManager] "
                "crash recovery success"
            )

        return state

    # =====================================================
    # CLEAR
    # =====================================================

    def clear(self):

        delete_checkpoint()

        self.state = None

        print(
            "[ResumeManager] "
            "checkpoint cleared"
        )

    # =====================================================
    # QUERY
    # =====================================================

    @property
    def current_node(self):

        if not self.state:
            return ""

        return (
            self.state.current_node
        )

    @property
    def is_resuming(self):

        return (

            self._decision is not None

            and

            self._decision.mode
            != ResumeStrategy.HARD_RESET
        )

    # =====================================================
    # SUMMARY
    # =====================================================

    def progress_summary(self):

        if self.state is None:

            return "No active state."

        total_nodes = len(

            self.state.full_plan.get(
                "data",
                [],
            )
        )

        completed = len([

            n for n in
            self.state.node_results.values()

            if n.status
            == NodeStatus.COMPLETED
        ])

        failed = len([

            n for n in
            self.state.node_results.values()

            if n.status
            == NodeStatus.FAILED
        ])

        percent = (
            completed / total_nodes * 100
            if total_nodes
            else 0
        )

        return (

            f"Progress: "
            f"{completed}/{total_nodes} "

            f"({percent:.1f}%) | "

            f"Failed={failed} | "

            f"Status={self.state.status.value}"
        )