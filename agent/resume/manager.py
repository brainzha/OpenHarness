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
            ResumeStrategy.NOOP,
            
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
        print(
            "[ResumeManager.save] "
            f"full_plan nodes = "
            f"{len(self.state.full_plan.get('data', []))}"
        )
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
    # NODE RUNTIME / FILE-LEVEL RESUME
    # =====================================================

    def get_node_runtime(
        self,
        node_id: str,
    ) -> Dict[str, Any]:
        """
        获取 node 运行态。

        用于 codegen 文件级断点：
        - completed_files: 已成功写入的文件
        - current_batch: 当前正在生成的 batch
        - failed_files: 失败文件
        - last_error: 最近错误
        """

        if self.state is None:
            return {}

        if not hasattr(self.state, "node_runtime"):
            print(f"[ResumeManager] not node_runtime")
            self.state.node_runtime = {}
        if node_id not in self.state.node_runtime:
            self.state.node_runtime[node_id] = {
                "status": "pending",
                "executor": "",
                "completed_files": [],
                "failed_files": [],
                "current_batch": [],
                "last_error": "",
                "updated_at": self._now(),
            }

        return self.state.node_runtime[node_id]

    def mark_node_running(
        self,
        node_id: str,
        executor: str = "",
    ):
        if self.state is None:
            return

        runtime = self.get_node_runtime(node_id)

        runtime["status"] = "running"
        runtime["executor"] = executor
        runtime["last_error"] = ""
        runtime["updated_at"] = self._now()

        self.state.current_node = node_id
        self.state.status = AgentStatus.RUNNING

        if self.auto_checkpoint:
            self.save()

    def mark_batch_started(
        self,
        node_id: str,
        batch_outputs: list,
    ):
        if self.state is None:
            return

        runtime = self.get_node_runtime(node_id)

        runtime["status"] = "running"
        runtime["current_batch"] = [
            self._normalize_file_path(p)
            for p in batch_outputs
        ]
        runtime["last_error"] = ""
        runtime["updated_at"] = self._now()

        self.state.current_node = node_id
        self.state.status = AgentStatus.RUNNING

        if self.auto_checkpoint:
            self.save()

    def mark_files_completed(
        self,
        node_id: str,
        files: list,
    ):
        """
        某个 batch 文件成功写入后立即调用。

        这是避免重复生成已成功文件的关键。
        """

        if self.state is None:
            return

        runtime = self.get_node_runtime(node_id)

        completed_files = runtime.setdefault(
            "completed_files",
            [],
        )
        print(f"[ResumeManager] completed_files {files}")
        for file_path in files:
            normalized = self._normalize_file_path(file_path)

            if normalized not in completed_files:
                completed_files.append(normalized)

        runtime["current_batch"] = []
        runtime["last_error"] = ""
        runtime["updated_at"] = self._now()
     

        if self.auto_checkpoint:
            self.save()

    def mark_node_failed(
        self,
        node_id: str,
        error: str,
        failed_files: Optional[list] = None,
    ):
        if self.state is None:
            return

        runtime = self.get_node_runtime(node_id)

        runtime["status"] = "failed"
        runtime["last_error"] = error
        runtime["failed_files"] = [
            self._normalize_file_path(p)
            for p in (failed_files or [])
        ]
        runtime["updated_at"] = self._now()

        self.state.current_node = node_id
        self.state.status = AgentStatus.REPAIR
        self.state.last_error = error

        if self.auto_checkpoint:
            self.save()

    def mark_node_completed(
        self,
        node_id: str,
        result_data=None,
    ):
        if self.state is None:
            return

        runtime = self.get_node_runtime(node_id)

        runtime["status"] = "success"
        runtime["current_batch"] = []
        runtime["failed_files"] = []
        runtime["last_error"] = ""
        runtime["result"] = result_data
        runtime["updated_at"] = self._now()

        self.state.current_node = node_id
        self.state.retry_count = 0
        self.state.last_output = result_data
        self.state.last_error = None

        if self.auto_checkpoint:
            self.save()

    def get_completed_files(
        self,
        node_id: str,
    ) -> list:
        runtime = self.get_node_runtime(node_id)
        
        return runtime.get(
            "completed_files",
            [],
        )

    def clear_node_runtime(
        self,
        node_id: str,
    ):
        if self.state is None:
            return

        if not hasattr(self.state, "node_runtime"):
            return

        if node_id in self.state.node_runtime:
            del self.state.node_runtime[node_id]

        if self.auto_checkpoint:
            self.save()

    def _normalize_file_path(
        self,
        path: str,
    ) -> str:
        if not path:
            return ""

        normalized = (
            path.replace("\\", "/")
            .strip()
        )

        if normalized.startswith("./"):
            normalized = normalized[2:]

        if normalized.startswith("webapp/"):
            normalized = normalized[len("webapp/"):]

        return normalized

    def _now(self) -> str:
        return time.strftime(
            "%Y-%m-%dT%H:%M:%S"
        )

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