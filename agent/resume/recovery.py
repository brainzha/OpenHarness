"""
resume/recovery.py

Crash Recovery
处理三类恢复场景：
  1. 异常中断恢复  —— 进程崩溃后从最近 checkpoint 恢复
  2. Tool failure recovery  —— 某个工具持续失败的处理
  3. Rollback strategy  —— 回滚到某个历史快照
"""

import json
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .agent_state import AgentState, StepResult
from .checkpoint import load_state_from_checkpoint, has_checkpoint, save_checkpoint
from .snapshot import load_snapshot, list_snapshots, delete_snapshot


FAILURE_LOG = Path("logs/failures.log")


def _log_failure(event: str, detail: str):
    """追加一条失败日志"""
    FAILURE_LOG.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "event": event,
        "detail": detail,
    }
    with open(FAILURE_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


# ─────────────────────────────────────────────
# 1. 异常中断恢复
# ─────────────────────────────────────────────

def recover_from_crash() -> Optional[AgentState]:
    """
    进程崩溃或意外退出后的恢复入口。
    从最近的 checkpoint 加载状态，并标记为 "resumed"。

    Returns:
        恢复的 AgentState，若无 checkpoint 则返回 None。
    """
    if not has_checkpoint():
        print("[Recovery] No checkpoint found, cannot recover.")
        return None

    state = load_state_from_checkpoint()
    if state is None:
        _log_failure("crash_recovery", "Checkpoint exists but failed to parse.")
        return None

    print(
        f"[Recovery] Crash recovery: resuming from step {state.current_step} "
        f"(session={state.session_id})"
    )
    _log_failure(
        "crash_recovery_success",
        f"Recovered to step {state.current_step}, session={state.session_id}",
    )
    return state


# ─────────────────────────────────────────────
# 2. Tool failure recovery
# ─────────────────────────────────────────────

class ToolFailurePolicy:
    """定义工具失败时的重试 & 降级策略"""

    # 各工具的最大重试次数（可从 config 加载，这里写死作为默认值）
    MAX_RETRIES: Dict[str, int] = {
        "bash": 3,
        "file": 2,
        "git": 2,
        "test": 3,
        "docker": 2,
        "default": 2,
    }

    # 某些工具失败后可以 skip（非关键步骤）
    SKIPPABLE_TOOLS = {"test", "docker"}

    @classmethod
    def max_retries(cls, tool_name: str) -> int:
        return cls.MAX_RETRIES.get(tool_name, cls.MAX_RETRIES["default"])

    @classmethod
    def is_skippable(cls, tool_name: str) -> bool:
        return tool_name in cls.SKIPPABLE_TOOLS


def handle_tool_failure(
    state: AgentState,
    failed_step: StepResult,
) -> Tuple[str, AgentState]:
    """
    工具执行失败后的处理逻辑。

    Returns:
        (action, updated_state)
        action 可能为：
          "retry"   → 重试当前步骤
          "skip"    → 跳过当前步骤（仅限可跳过的工具）
          "abort"   → 超过最大重试，终止
    """
    tool = failed_step.tool
    max_retries = ToolFailurePolicy.max_retries(tool)

    # 记录失败
    state.failed_steps.append(failed_step)
    state.retry_count += 1

    _log_failure(
        "tool_failure",
        f"step={failed_step.step_id}, tool={tool}, "
        f"retry={state.retry_count}/{max_retries}, error={failed_step.error}",
    )

    if state.retry_count <= max_retries:
        print(f"[Recovery] Tool '{tool}' failed, retry {state.retry_count}/{max_retries}")
        return "retry", state

    # 超过重试次数
    if ToolFailurePolicy.is_skippable(tool):
        print(f"[Recovery] Tool '{tool}' exceeded retries, skipping step.")
        state.retry_count = 0  # 重置重试计数，继续下一步
        state.current_step += 1
        return "skip", state

    print(f"[Recovery] Tool '{tool}' exceeded retries, aborting.")
    return "abort", state


# ─────────────────────────────────────────────
# 3. Rollback strategy
# ─────────────────────────────────────────────

def list_rollback_points() -> List[Dict]:
    """
    列出所有可回滚的快照点。
    每个快照对应一个执行步骤，可选择性回滚到任意历史节点。

    Returns:
        [{"step_id": ..., "file": ...}, ...]
    """
    snapshots = list_snapshots()
    points = []
    for filename in snapshots:
        # 文件名格式：step_{step_id}.json
        step_id = filename.replace("step_", "").replace(".json", "")
        points.append({"step_id": step_id, "file": filename})
    return points


def rollback_to_step(state: AgentState, target_step: int) -> AgentState:
    """
    回滚到指定步骤。
    做法：
      - 从当前 state 截断 completed_steps 到 target_step 之前
      - 重置 current_step
      - 清理 target_step 之后的快照文件

    Args:
        state:       当前 AgentState
        target_step: 要回滚到的步骤索引

    Returns:
        回滚后的 AgentState
    """
    if target_step < 0 or target_step > state.current_step:
        raise ValueError(
            f"Invalid rollback target: {target_step} "
            f"(current step is {state.current_step})"
        )

    print(f"[Recovery] Rolling back from step {state.current_step} → step {target_step}")

    # 截断已完成步骤列表，保留 target_step 之前的
    state.completed_steps = [
        s for s in state.completed_steps
        if _step_index(s.step_id) < target_step
    ]

    # 清除失败记录（重新尝试）
    state.failed_steps = []
    state.retry_count = 0
    state.current_step = target_step
    state.last_output = None

    # 删除 target_step 及之后的快照文件
    for point in list_rollback_points():
        try:
            idx = int(point["step_id"])
            if idx >= target_step:
                delete_snapshot(point["step_id"])
        except ValueError:
            pass  # step_id 非数字则忽略

    _log_failure(
        "rollback",
        f"Rolled back to step {target_step}",
    )

    # 保存回滚后的新 checkpoint
    save_checkpoint(state)

    return state


def _step_index(step_id: str) -> int:
    """从 step_id 解析出数字索引，解析失败返回 0"""
    try:
        return int(step_id)
    except ValueError:
        return 0
