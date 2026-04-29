"""
resume/__init__.py

Resume 模块公开 API。
外部代码（如 agent.py / main.py）只需从此导入，无需直接依赖子模块。
"""

from .manager import ResumeManager
from .strategy import ResumeStrategy, ResumeDecision, decide_resume_strategy
from .checkpoint import has_checkpoint, save_checkpoint, load_state_from_checkpoint, delete_checkpoint
from .snapshot import RuntimeSnapshot, save_snapshot, load_snapshot
from .recovery import recover_from_crash, handle_tool_failure, rollback_to_step
from .agent_state import AgentState,AgentStatus, StepResult,InnerResult,StepStatus
from .file_registry import FileRegistry
from .diff_engine import DiffEngine
from .restore_engine import RestoreEngine
from .checkpoint_mode import CheckpointMode
__all__ = [
    # 主入口
    "ResumeManager",
    # 策略
    "ResumeMode",
    "ResumeDecision",
    "decide_resume_strategy",
    # Checkpoint
    "has_checkpoint",
    "save_checkpoint",
    "load_state_from_checkpoint",
    "delete_checkpoint",
    # Snapshot
    "RuntimeSnapshot",
    "save_snapshot",
    "load_snapshot",
    # Recovery
    "recover_from_crash",
    "handle_tool_failure",
    "rollback_to_step",
    # State
    "AgentState",
    "StepResult",
]
