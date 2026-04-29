# =============================
# runtime/node.py
# =============================

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class ExecNode:
    """
    Execution Graph Node
    """

    id: str
    step_index: int
    step: Dict[str, Any]
    dependencies: List[str] = field(default_factory=list)
    status: str = "pending"  # pending/running/done/failed
    results: List[Any] = field(default_factory=list)
    retry_count: int = 0
    max_retries: int = 2

    def can_retry(self) -> bool:
        return self.retry_count < self.max_retries
