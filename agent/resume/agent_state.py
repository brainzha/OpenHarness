"""
agent/state.py 的简化引用版本，供 resume 模块内部使用。
实际项目中应从 agent.state 导入。
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from enum import Enum
@dataclass
class InnerResult:
    stdout: str = ""
    stderr: str = ""
    returncode: int = 1

class StepStatus(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"

class AgentStatus(str, Enum):
    RUNNING = "running"
    REPAIR = "repair"
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    
@dataclass
class StepResult:
    step_id: str
    tool: str
    status: StepStatus         
    output: Any = None
    error: Optional[str] = None

@dataclass
class AgentState:
    # 核心目标
    goal: str = ""
    # running / repair / paused / completed / failed
    status: AgentStatus = AgentStatus.RUNNING
    
    plan_frozen: bool = False
    plan_hash: str = ""
    # 规划产出
    full_plan: List[Dict] = field(default_factory=list)     # [{id, tool, args, desc}, ...]
    current_step: int = 0                                    # 当前执行到第几步

    # 执行记录
    completed_steps: List[StepResult] = field(default_factory=list)
    failed_steps: List[StepResult] = field(default_factory=list)

    # 重试控制
    retry_count: int = 0
    max_retries: int = 3

    # 上下文摘要（长任务压缩后的记忆）
    context_summary: str = ""

    # 最近一次工具输出
    last_output: Any = None

    success: bool = False
    # 元信息
    session_id: str = ""
    created_at: str = ""
    updated_at: str = ""
    finished_at: str = ""
