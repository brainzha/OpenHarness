from dataclasses import (
    dataclass,
    field,
    asdict,
)

from typing import (
    Any,
    Dict,
    List,
    Optional,
)

from enum import Enum


# =========================================================
# NODE STATUS
# =========================================================

class NodeStatus(str, Enum):

    PENDING = "pending"

    RUNNING = "running"

    COMPLETED = "completed"

    FAILED = "failed"

    BLOCKED = "blocked"

    SKIPPED = "skipped"


# =========================================================
# AGENT STATUS
# =========================================================

class AgentStatus(str, Enum):

    IDLE = "idle"

    RUNNING = "running"

    REPAIR = "repair"

    COMPLETED = "completed"

    FAILED = "failed"


# =========================================================
# INNER RESULT
# =========================================================

@dataclass
class InnerResult:

    stdout: str = ""

    stderr: str = ""

    returncode: int = 0

    def to_dict(self):

        return asdict(self)

    @classmethod
    def from_dict(cls, data):

        return cls(**data)


# =========================================================
# NODE RESULT
# =========================================================

@dataclass
class NodeResult:

    node_id: str

    status: NodeStatus

    result: Any = None

    error: Optional[str] = None

    started_at: str = ""

    finished_at: str = ""

    retry_count: int = 0

    def to_dict(self):

        data = asdict(self)

        data["status"] = self.status.value

        return data

    @classmethod
    def from_dict(cls, data):

        return cls(
            node_id=data["node_id"],

            status=NodeStatus(
                data["status"]
            ),

            result=data.get("result"),

            error=data.get("error"),

            started_at=data.get(
                "started_at",
                "",
            ),

            finished_at=data.get(
                "finished_at",
                "",
            ),

            retry_count=data.get(
                "retry_count",
                0,
            ),
        )


# =========================================================
# AGENT STATE
# =========================================================

@dataclass
class AgentState:

    # =====================================================
    # GOAL
    # =====================================================

    goal: str = ""

    status: AgentStatus = (
        AgentStatus.IDLE
    )

    success: bool = False

    # =====================================================
    # PLAN
    # =====================================================

    full_plan: Dict[str, Any] = field(
        default_factory=dict
    )

    plan_version: int = 0

    plan_hash: str = ""

    plan_frozen: bool = False
    # node status
    node_runtime: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    
    # =====================================================
    # GRAPH RUNTIME
    # =====================================================

    current_node: str = ""

    node_results: Dict[
        str,
        NodeResult
    ] = field(default_factory=dict)

    # =====================================================
    # RETRY
    # =====================================================

    retry_count: int = 0

    max_retries: int = 3

    # =====================================================
    # CONTEXT
    # =====================================================

    context_summary: str = ""

    last_output: Any = None

    last_error: Optional[str] = None

    # =====================================================
    # SESSION
    # =====================================================

    session_id: str = ""

    created_at: str = ""

    updated_at: str = ""

    finished_at: str = ""

    # =====================================================
    # SERIALIZATION
    # =====================================================

    def to_dict(self):

        return {

            "goal":
                self.goal,

            "status":
                self.status.value,

            "success":
                self.success,

            # ---------------------------------------------
            # PLAN
            # ---------------------------------------------

            "full_plan":
                self.full_plan,

            "plan_version":
                self.plan_version,

            "plan_hash":
                self.plan_hash,

            "plan_frozen":
                self.plan_frozen,
            "node_runtime": self.node_runtime,
            # ---------------------------------------------
            # GRAPH
            # ---------------------------------------------

            "current_node":
                self.current_node,

            "node_results": {

                node_id:
                    result.to_dict()

                for node_id, result
                in self.node_results.items()
            },

            # ---------------------------------------------
            # RETRY
            # ---------------------------------------------

            "retry_count":
                self.retry_count,

            "max_retries":
                self.max_retries,

            # ---------------------------------------------
            # CONTEXT
            # ---------------------------------------------

            "context_summary":
                self.context_summary,

            "last_output":
                str(self.last_output)
                if self.last_output
                is not None
                else None,

            "last_error":
                self.last_error,

            # ---------------------------------------------
            # SESSION
            # ---------------------------------------------

            "session_id":
                self.session_id,

            "created_at":
                self.created_at,

            "updated_at":
                self.updated_at,

            "finished_at":
                self.finished_at,
        }

    # =====================================================
    # DESERIALIZATION
    # =====================================================

    @classmethod
    def from_dict(cls, data):

        node_results = {

            node_id:
                NodeResult.from_dict(
                    result
                )

            for node_id, result
            in data.get(
                "node_results",
                {},
            ).items()
        }

        return cls(

            goal=data.get(
                "goal",
                "",
            ),

            status=AgentStatus(
                data.get(
                    "status",
                    "idle",
                )
            ),

            success=data.get(
                "success",
                False,
            ),

            # ---------------------------------------------
            # PLAN
            # ---------------------------------------------

            full_plan=data.get(
                "full_plan",
                {},
            ),

            plan_version=data.get(
                "plan_version",
                0,
            ),

            plan_hash=data.get(
                "plan_hash",
                "",
            ),

            plan_frozen=data.get(
                "plan_frozen",
                False,
            ),
            
            node_runtime = data.get(
                "node_runtime",
                {},
            ),

            # ---------------------------------------------
            # GRAPH
            # ---------------------------------------------

            current_node=data.get(
                "current_node",
                "",
            ),

            node_results=node_results,

            # ---------------------------------------------
            # RETRY
            # ---------------------------------------------

            retry_count=data.get(
                "retry_count",
                0,
            ),

            max_retries=data.get(
                "max_retries",
                3,
            ),

            # ---------------------------------------------
            # CONTEXT
            # ---------------------------------------------

            context_summary=data.get(
                "context_summary",
                "",
            ),

            last_output=data.get(
                "last_output",
            ),

            last_error=data.get(
                "last_error",
            ),

            # ---------------------------------------------
            # SESSION
            # ---------------------------------------------

            session_id=data.get(
                "session_id",
                "",
            ),

            created_at=data.get(
                "created_at",
                "",
            ),

            updated_at=data.get(
                "updated_at",
                "",
            ),

            finished_at=data.get(
                "finished_at",
                "",
            ),
        )