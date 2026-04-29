"""
resume/manager.py

ResumeManager（核心）
Resume 模块的统一入口，整合：
  - checkpoint 检测与加载
  - resume 策略决策
  - crash recovery
  - 状态持久化
  - task continuation 支持

Agent 只需与 ResumeManager 交互，不直接调用底层子模块。
"""

import time
import uuid
from typing import Any, Callable, Dict, Optional

from .agent_state import AgentState, StepResult
from .checkpoint import (
    delete_checkpoint,
    has_checkpoint,
    load_state_from_checkpoint,
    save_checkpoint,
)
from .recovery import recover_from_crash, handle_tool_failure
from .snapshot import RuntimeSnapshot, save_snapshot, load_snapshot, capture_env_state
from .strategy import ResumeStrategy, ResumeDecision, decide_resume_strategy, describe_decision


class ResumeManager:
    """
    Resume 模块的门面（Facade）。
    Agent 通过此类完成所有与断点续跑相关的操作。
    """

    def __init__(self, goal: str = "", auto_checkpoint: bool = True):
        """
        Args:
            goal:             当前任务目标字符串
            auto_checkpoint:  每步执行后是否自动保存 checkpoint
        """
        self.goal = goal
        self.auto_checkpoint = auto_checkpoint
        self.state: Optional[AgentState] = None
        self._decision: Optional[ResumeDecision] = None

    # ─────────────────────────────────────────
    # 启动：判断 Fresh Start 还是 Resume
    # ─────────────────────────────────────────

    def initialize(self) -> ResumeDecision:
        """
        Agent 启动时调用，返回 ResumeDecision 告知上层走哪条路径。

        调用后 self.state 会被设置：
          - FULL_RESUME / PARTIAL_REPLAN → 已加载的历史 state
          - HARD_RESET                   → None（由 Agent 创建新 state）
        """
        decision = decide_resume_strategy(goal=self.goal)
        self._decision = decision
        # print(f"[Resumemanager] resume_strategy {describe_decision(decision)}")

        if decision.mode in (ResumeStrategy.FULL_RESUME, ResumeStrategy.PARTIAL_REPLAN):
            self.state = decision.state
        else:
            # HARD_RESET：创建全新 state
            self.state = self._create_fresh_state()

        return decision

    def _create_fresh_state(self) -> AgentState:
        """创建一个新的 AgentState 并初始化元信息"""
        state = AgentState(
            goal=self.goal,
            session_id=str(uuid.uuid4())[:8],
            created_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            updated_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
        )
        return state

    # ─────────────────────────────────────────
    # Crash Recovery
    # ─────────────────────────────────────────

    def try_crash_recovery(self) -> Optional[AgentState]:
        """
        主动触发 crash recovery（例如检测到异常退出标志时调用）。
        成功则更新 self.state 并返回，失败返回 None。
        """
        state = recover_from_crash()
        if state is not None:
            self.state = state
        return state

    # ─────────────────────────────────────────
    # Checkpoint 持久化
    # ─────────────────────────────────────────

    def save(self, memory_snapshot: Optional[Dict] = None, metadata: Optional[Dict] = None):
        """
        保存当前 state 到 checkpoint。
        Agent 每一步执行完后调用（auto_checkpoint=True 时由 after_step 自动触发）。
        """
        print(f"[Resumemanager] save {self.state}")
        if self.state is None:
            return
        self.state.updated_at = time.strftime("%Y-%m-%dT%H:%M:%S")
        
        save_checkpoint(self.state, memory_snapshot=memory_snapshot, extra_metadata=metadata)

    def load_previous(self) -> Optional[AgentState]:
        """手动加载最近一次 checkpoint（调试用）"""
        return load_state_from_checkpoint()

    def clear(self):
        """任务完成后清除 checkpoint，避免下次误 resume"""
        delete_checkpoint()
        self.state = None
        print("[ResumeManager] Checkpoint cleared.")

    # ─────────────────────────────────────────
    # Step 生命周期钩子
    # ─────────────────────────────────────────

    def before_step(self, step_index: int, step_info: Dict) -> RuntimeSnapshot:
        """
        每步执行前调用，创建并返回该步骤的 RuntimeSnapshot。
        顺便采集一次环境状态作为 baseline。
        """
        snap = RuntimeSnapshot(
            step_id=str(step_index),
            session_id=self.state.session_id if self.state else "",
        )
        snap.set_env_state(capture_env_state())
        return snap

    def after_step(
        self,
        step_result: StepResult,
        snapshot: Optional[RuntimeSnapshot] = None,
        memory_snapshot: Optional[Dict] = None,
    ):
        """
        每步执行后调用：
          1. 更新 AgentState（追加完成步骤，推进 current_step）
          2. 保存 RuntimeSnapshot
          3. 如果 auto_checkpoint=True，自动持久化 checkpoint
        """
        if self.state is None:
            return

        if step_result.status == "success":
            self.state.completed_steps.append(step_result)
            self.state.current_step += 1
            self.state.retry_count = 0  # 成功后重置重试计数
            self.state.last_output = step_result.output
        else:
            # 失败的步骤记录，但 current_step 不推进
            self.state.failed_steps.append(step_result)

        # 保存 snapshot
        if snapshot is not None:
            save_snapshot(snapshot)

        # 自动 checkpoint
        if self.auto_checkpoint:
            self.save(memory_snapshot=memory_snapshot)

    # ─────────────────────────────────────────
    # Tool Failure 处理
    # ─────────────────────────────────────────

    def on_tool_failure(self, failed_step: StepResult) -> str:
        """
        工具失败时调用，返回建议动作：
          "retry" | "skip" | "abort"
        同时更新 self.state。
        """
        if self.state is None:
            return "abort"

        action, self.state = handle_tool_failure(self.state, failed_step)
        # 失败后立即保存，确保 retry_count 等信息不丢
        self.save()
        return action

    # ─────────────────────────────────────────
    # 状态查询
    # ─────────────────────────────────────────

    @property
    def current_step(self) -> int:
        return self.state.current_step if self.state else 0

    @property
    def is_resuming(self) -> bool:
        """当前是否处于 resume 模式（非首次启动）"""
        return (
            self._decision is not None
            and self._decision.mode != ResumeMode.HARD_RESET
        )

    def progress_summary(self) -> str:
        """返回当前执行进度的简洁摘要"""
        if self.state is None:
            return "No active state."
        total = len(self.state.full_plan)
        done = self.state.current_step
        pct = (done / total * 100) if total else 0
        return (
            f"Progress: {done}/{total} steps ({pct:.1f}%) | "
            f"Failed: {len(self.state.failed_steps)} | "
            f"Retries: {self.state.retry_count}"
        )
