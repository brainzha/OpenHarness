"""
resume/strategy.py

Graph Runtime Resume Strategy

根据 checkpoint 中的 AgentState 判断恢复策略。

策略：
  1. FULL_RESUME
  2. PARTIAL_REPLAN
  3. HARD_RESET
"""

import time
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from .agent_state import (
    AgentState,
    AgentStatus,
    NodeStatus,
)

from .checkpoint import (
    load_state_from_checkpoint,
    load_checkpoint,
)


# =========================================================
# STRATEGY ENUM
# =========================================================

class ResumeStrategy(Enum):
    AUTO = "auto"
    FULL_RESUME = "full_resume"
    PARTIAL_REPLAN = "partial_replan"
    HARD_RESET = "hard_reset"
    COMPLETED = "completed"
    REPAIR = "repair"
    NOOP = "noop"

@dataclass
class ResumeDecision:
    mode: ResumeStrategy
    reason: str
    state: Optional[AgentState] = None
    resume_from_node: str = ""


# =========================================================
# CONFIG
# =========================================================

MAX_CHECKPOINT_AGE_SECONDS = 60 * 60 * 24
MAX_ACCEPTABLE_FAILURES = 3
MIN_PROGRESS_RATIO = 0.1


# =========================================================
# MAIN DECISION
# =========================================================

def decide_resume_strategy(
    goal: Optional[str] = None,
    mode: ResumeStrategy = ResumeStrategy.AUTO,
) -> ResumeDecision:
    """
    决定本次运行应该如何恢复。

    注意：
    - 不再使用 current_step / failed_steps
    - Runtime 自己根据 current_node / node_results 继续执行
    """
    decision = None
    if mode == ResumeStrategy.HARD_RESET:
        decision = ResumeDecision(
            mode=ResumeStrategy.HARD_RESET,
            reason="User requested hard reset.",
        )

    payload = load_checkpoint()

    if payload is None:
        decision = ResumeDecision(
            mode=ResumeStrategy.HARD_RESET,
            reason="No checkpoint found, fresh start.",
        )

    age_seconds = _checkpoint_age(payload.get("saved_at", ""))

    if age_seconds is not None and age_seconds > MAX_CHECKPOINT_AGE_SECONDS:
        decision = ResumeDecision(
            mode=ResumeStrategy.HARD_RESET,
            reason=(
                f"Checkpoint too old "
                f"({age_seconds:.0f}s > {MAX_CHECKPOINT_AGE_SECONDS}s)."
            ),
        )

    state = load_state_from_checkpoint()
    
    if state is None:
        decision = ResumeDecision(
            mode=ResumeStrategy.HARD_RESET,
            reason="Checkpoint parse error.",
        )

    if goal and state.goal and goal.strip() != state.goal.strip():
        decision = ResumeDecision(
            mode=ResumeStrategy.HARD_RESET,
            reason=f"Goal changed: '{state.goal}' → '{goal}'.",
            state=state,
        )

    if not state.full_plan:
        decision = ResumeDecision(
            mode=ResumeStrategy.HARD_RESET,
            reason="Checkpoint has no full_plan.",
            state=state,
        )

    if state.status == AgentStatus.COMPLETED:
        decision = ResumeDecision(
            mode=ResumeStrategy.COMPLETED,
            reason="Previous run already completed.",
            state=state,
        )

    total_nodes = _estimate_total_nodes(state)
    completed_nodes = _count_nodes_by_status(
        state,
        NodeStatus.COMPLETED,
    )

    failed_nodes = _count_nodes_by_status(
        state,
        NodeStatus.FAILED,
    )

    progress_ratio = (
        completed_nodes / total_nodes
        if total_nodes > 0
        else 0
    )

    if failed_nodes > MAX_ACCEPTABLE_FAILURES:
        if progress_ratio < MIN_PROGRESS_RATIO:
            decision = ResumeDecision(
                mode=ResumeStrategy.HARD_RESET,
                reason=(
                    f"Too many failed nodes ({failed_nodes}) "
                    f"with minimal progress ({progress_ratio:.0%})."
                ),
                state=state,
            )

        decision = ResumeDecision(
            mode=ResumeStrategy.PARTIAL_REPLAN,
            reason=(
                f"Too many failed nodes ({failed_nodes}), "
                f"partial replan from node {state.current_node or 'unknown'}."
            ),
            state=state,
            resume_from_node=state.current_node,
        )
    if completed_nodes == total_nodes:
        mode = ResumeStrategy.NOOP
    else:
        mode = ResumeStrategy.FULL_RESUME
    decision = ResumeDecision(
        mode=mode,
        reason=(
            f"Checkpoint valid. "
            f"Completed nodes: {completed_nodes}/{total_nodes} "
            f"({progress_ratio:.0%})."
        ),
        state=state,
        resume_from_node=state.current_node,
    )
    print(f"[Strategey] reason {decision.reason} ")
    return decision 


# =========================================================
# HELPERS
# =========================================================

def _checkpoint_age(saved_at: str) -> Optional[float]:
    try:
        saved_time = time.mktime(
            time.strptime(saved_at, "%Y%m%d_%H%M%S")
        )
        return time.time() - saved_time
    except Exception:
        return None


def _count_nodes_by_status(
    state: AgentState,
    status: NodeStatus,
) -> int:
    # print(f"[Strategy] node_results {state.node_results}")
    return sum(
        1
        for result in state.node_results.values()
        if result.status == status
    )


def _estimate_total_nodes(state: AgentState) -> int:
    """
    尽量估算总 node 数。

    优先级：
    1. full_plan["graph"]["nodes"]
    2. full_plan["nodes"]
    3. full_plan["data"]
    4. node_results
    """

    plan = state.full_plan or {}

    if isinstance(plan, dict):
        graph = plan.get("graph", {})

        if isinstance(graph, dict):
            nodes = graph.get("nodes")
            if isinstance(nodes, list):
                return len(nodes)

        nodes = plan.get("nodes")
        if isinstance(nodes, list):
            return len(nodes)

        data = plan.get("data")
        if isinstance(data, list):
            return len(data)

    return max(len(state.node_results), 1)


# =========================================================
# DISPLAY
# =========================================================

def describe_decision(decision: ResumeDecision) -> str:
    mode_labels = {
        ResumeStrategy.FULL_RESUME: "✅ FULL RESUME",
        ResumeStrategy.PARTIAL_REPLAN: "🔄 PARTIAL REPLAN",
        ResumeStrategy.HARD_RESET: "🔁 HARD RESET",
        ResumeStrategy.AUTO: "🤖 AUTO",
    }

    label = mode_labels.get(
        decision.mode,
        str(decision.mode),
    )

    lines = [
        f"[Strategy] {label}",
        f"  Reason : {decision.reason}",
    ]

    if decision.resume_from_node:
        lines.append(
            f"  From node: {decision.resume_from_node}"
        )

    return "\n".join(lines)