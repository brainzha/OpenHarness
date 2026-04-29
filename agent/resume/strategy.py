"""
resume/strategy.py

Resume Strategy
核心决策模块：根据 checkpoint 的状态判断应该走哪条恢复路径。

三种策略：
  1. FULL_RESUME   → 状态完整，直接从断点继续执行，无需重新规划
  2. PARTIAL_REPLAN → 状态部分有效，保留已完成步骤，重新规划剩余部分
  3. HARD_RESET    → 状态损坏或过于陈旧，丢弃所有历史，重新开始
"""

import time
from dataclasses import dataclass
from enum import Enum
from typing import Dict, Optional, Tuple

from .agent_state import AgentState
from .checkpoint import load_checkpoint


# ─────────────────────────────────────────────
# 策略枚举
# ─────────────────────────────────────────────

class ResumeStrategy(Enum):
    AUTO = "auto"  
    FULL_RESUME = "full_resume"      # 直接续跑
    PARTIAL_REPLAN = "partial_replan"  # 保留进度，重规划剩余
    HARD_RESET = "hard_reset"          # 全部重来


@dataclass
class ResumeDecision:
    mode: ResumeStrategy
    reason: str                       # 决策原因（方便日志和调试）
    state: Optional[AgentState]       # 可用的 state（HARD_RESET 时为 None）
    resume_from_step: int = 0         # PARTIAL_REPLAN 时从哪步开始重规划


# ─────────────────────────────────────────────
# 决策配置
# ─────────────────────────────────────────────

# checkpoint 最长有效时间（秒），超过则触发 HARD_RESET
MAX_CHECKPOINT_AGE_SECONDS = 60 * 60 * 24  # 24 小时

# failed_steps 数量阈值：超过此值认为当前计划不可信，触发 PARTIAL_REPLAN
MAX_ACCEPTABLE_FAILURES = 3

# 计划完成度阈值：已完成比例 < 此值时，PARTIAL_REPLAN 意义不大，直接 HARD_RESET
MIN_PROGRESS_RATIO = 0.1


# ─────────────────────────────────────────────
# 主决策逻辑
# ─────────────────────────────────────────────

def decide_resume_strategy(goal: Optional[str] = None) -> ResumeDecision:
    """
    读取磁盘上的 checkpoint，决定 resume 策略。

    Args:
        goal: 本次启动传入的目标字符串。
              若与 checkpoint 中的 goal 不同，强制 HARD_RESET。

    Returns:
        ResumeDecision 包含模式、原因和可用状态。
    """
    payload = load_checkpoint()
    # print(f"[Strategy] payload {payload}")
    # ── 无 checkpoint ──────────────────────────
    if payload is None:
        return ResumeDecision(
            mode=ResumeMode.HARD_RESET,
            reason="No checkpoint found, fresh start.",
            state=None,
        )
    
    # ── 解析状态 ────────────────────────────────
    try:
        state = _parse_state(payload)
    except Exception as e:
        return ResumeDecision(
            mode=ResumeMode.HARD_RESET,
            reason=f"Checkpoint parse error: {e}",
            state=None,
        )
    
    # ── Goal 变更检测 ────────────────────────────
    if goal and state.goal and goal.strip() != state.goal.strip():
        # print(f"[Stragey] goal {goal} state.goal {state.goal.strip()}")
        return ResumeDecision(
            mode=ResumeStrategy.HARD_RESET,
            reason=f"Goal changed: '{state.goal}' → '{goal}'",
            state=None,
        )
   
    # ── Checkpoint 过期检测 ──────────────────────
    age_seconds = _checkpoint_age(payload.get("saved_at", ""))
    if age_seconds is not None and age_seconds > MAX_CHECKPOINT_AGE_SECONDS:
        return ResumeDecision(
            mode=ResumeMode.HARD_RESET,
            reason=f"Checkpoint too old ({age_seconds:.0f}s > {MAX_CHECKPOINT_AGE_SECONDS}s)",
            state=None,
        )
    
    # ── 计划完整性检测 ───────────────────────────
    if not state.full_plan:
        return ResumeDecision(
            mode=ResumeMode.HARD_RESET,
            reason="Checkpoint has no plan, cannot resume.",
            state=None,
        )

    total_steps = len(state.full_plan)
    completed = state.current_step
    progress_ratio = completed / total_steps if total_steps > 0 else 0
    
    # ── 失败步骤过多 → PARTIAL_REPLAN ───────────
    failure_count = len(state.failed_steps)
    if failure_count > MAX_ACCEPTABLE_FAILURES:
        if progress_ratio < MIN_PROGRESS_RATIO:
            # 进度太少，重新规划也没意义，直接重置
            return ResumeDecision(
                mode=ResumeMode.HARD_RESET,
                reason=(
                    f"Too many failures ({failure_count}) "
                    f"with minimal progress ({progress_ratio:.0%}), hard reset."
                ),
                state=None,
            )
        # 保留已完成进度，从失败点重新规划
        replan_from = _earliest_failure_step(state)
        return ResumeDecision(
            mode=ResumeMode.PARTIAL_REPLAN,
            reason=f"Too many failures ({failure_count}), partial replan from step {replan_from}.",
            state=state,
            resume_from_step=replan_from,
        )
    
    # ── 任务已全部完成 → 不需要 resume ───────────
    if completed >= total_steps:
        return ResumeDecision(
            mode=ResumeMode.HARD_RESET,
            reason="All steps already completed, no resume needed.",
            state=state,   # 保留 state 供上层参考
        )
        
    # ── 正常断点续跑 ─────────────────────────────
    return ResumeDecision(
        mode=ResumeMode.FULL_RESUME,
        reason=(
            f"Checkpoint valid. Resuming from step {completed}/{total_steps} "
            f"({progress_ratio:.0%} done)."
        ),
        state=state,
        resume_from_step=completed,
    )


# ─────────────────────────────────────────────
# 辅助函数
# ─────────────────────────────────────────────

def _parse_state(payload: Dict) -> AgentState:
    """从 payload dict 构建 AgentState（依赖 checkpoint 模块的反序列化逻辑）"""
    from .checkpoint import _dict_to_state
    return _dict_to_state(payload["state"])


def _checkpoint_age(saved_at: str) -> Optional[float]:
    """
    计算 checkpoint 距今多少秒。
    saved_at 格式："%Y%m%d_%H%M%S"
    解析失败返回 None。
    """
    try:
        saved_time = time.mktime(time.strptime(saved_at, "%Y%m%d_%H%M%S"))
        return time.time() - saved_time
    except Exception:
        return None


def _earliest_failure_step(state: AgentState) -> int:
    """找到最早失败的步骤索引，作为 PARTIAL_REPLAN 的起始点"""
    if not state.failed_steps:
        return state.current_step

    min_idx = state.current_step
    for step in state.failed_steps:
        try:
            idx = int(step.step_id)
            if idx < min_idx:
                min_idx = idx
        except ValueError:
            pass
    return min_idx


# ─────────────────────────────────────────────
# 策略描述（方便打印）
# ─────────────────────────────────────────────

def describe_decision(decision: ResumeDecision) -> str:
    """返回人类可读的决策摘要"""
    mode_labels = {
        ResumeMode.FULL_RESUME: "✅ FULL RESUME",
        ResumeMode.PARTIAL_REPLAN: "🔄 PARTIAL REPLAN",
        ResumeMode.HARD_RESET: "🔁 HARD RESET",
    }
    label = mode_labels.get(decision.mode, str(decision.mode))
    lines = [
        f"[Strategy] {label}",
        f"  Reason : {decision.reason}",
    ]
    if decision.mode != ResumeMode.HARD_RESET:
        lines.append(f"  From step: {decision.resume_from_step}")
    return "\n".join(lines)
