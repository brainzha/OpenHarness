from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional


class NodeStatus:

    PENDING = "PENDING"

    RUNNING = "RUNNING"

    SUCCESS = "SUCCESS"

    FAILED = "FAILED"

    BLOCKED = "BLOCKED"

    SKIPPED = "SKIPPED"

    COMPLETED = "completed"
    
@dataclass
class ExecutionNode:
    id: str

    step_index: int
    title: str

    step: Dict[str, Any]

    dependencies: List[str] = field(default_factory=list)

    status: str = NodeStatus.PENDING

    result: Optional[Dict[str, Any]] = None

    retries: int = 0

    metadata: Dict[str, Any] = field(default_factory=dict)

    # 是否需要动态展开 subgraph
    expandable: bool = False

    # 是否已经展开
    expanded: bool = False

    def mark_running(self):
        self.status = NodeStatus.RUNNING

    def mark_completed(self, result=None):
        self.status = NodeStatus.COMPLETED
        self.result = result

    def mark_failed(self, error=None):
        self.status = NodeStatus.FAILED
        self.result = {
            "error": str(error)
        }