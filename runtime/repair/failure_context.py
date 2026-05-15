# runtime/repair/failure.py

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class FailureContext:
    """
    一次执行失败的上下文。

    由 NodeExecutor / ExecutionEngine 传入 RepairLoop。
    """

    node_id: str
    action: Dict[str, Any]

    command: str = ""
    cwd: str = "."
    stdout: str = ""
    stderr: str = ""
    returncode: Optional[int] = None

    original_stdout: str = ""
    original_stderr: str = ""

    files: List[Dict[str, Any]] = field(default_factory=list)
    related_files: List[str] = field(default_factory=list)

    attempt: int = 0
    is_user_feedback: bool = False
    feedback: str = ""
    
@dataclass
class FailureDiagnosis:
    """
    结构化诊断结果。
    """

    error_type: str
    summary: str
    likely_files: List[str] = field(default_factory=list)
    hints: List[str] = field(default_factory=list)
    confidence: float = 0.5