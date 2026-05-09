"""
resume/recovery.py

Graph Runtime Recovery

处理三类恢复场景：
  1. Crash Recovery
  2. Node Failure Recovery
  3. Rollback Strategy
"""

import json
import time
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .agent_state import (
    AgentState,
    AgentStatus,
    NodeResult,
    NodeStatus,
)

from .checkpoint import (
    load_state_from_checkpoint,
    has_checkpoint,
    save_checkpoint,
)

from .snapshot import (
    list_snapshots,
    delete_snapshot,
)


FAILURE_LOG = Path("logs/failures.log")


# =========================================================
# RECOVERY ACTION
# =========================================================

class RecoveryAction(str, Enum):
    RETRY = "retry"
    SKIP = "skip"
    ABORT = "abort"


# =========================================================
# LOGGING
# =========================================================

def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _log_failure(event: str, detail: str):
    FAILURE_LOG.parent.mkdir(parents=True, exist_ok=True)

    entry = {
        "time": _now(),
        "event": event,
        "detail": detail,
    }

    with open(FAILURE_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# =========================================================
# 1. CRASH RECOVERY
# =========================================================

def recover_from_crash() -> Optional[AgentState]:
    """
    从 checkpoint 恢复 Graph Runtime 状态。
    """

    if not has_checkpoint():
        print("[Recovery] No checkpoint found.")
        return None

    state = load_state_from_checkpoint()

    if state is None:
        _log_failure(
            "crash_recovery_failed",
            "Checkpoint exists but failed to parse.",
        )
        return None

    state.status = AgentStatus.REPAIR
    state.updated_at = _now()

    print(
        f"[Recovery] Crash recovered. "
        f"current_node={state.current_node}, "
        f"session={state.session_id}"
    )

    _log_failure(
        "crash_recovery_success",
        f"Recovered current_node={state.current_node}, session={state.session_id}",
    )

    save_checkpoint(state)

    return state


# =========================================================
# 2. NODE FAILURE RECOVERY
# =========================================================

class NodeFailurePolicy:
    """
    节点失败后的重试 / 降级策略。

    注意：
    - node_id 是 runtime 层概念
    - tool_name 是 executor 层概念
    """

    MAX_RETRIES: Dict[str, int] = {
        "bash": 3,
        "file": 2,
        "git": 2,
        "test": 3,
        "docker": 2,
        "default": 2,
    }

    SKIPPABLE_TOOLS = {
        "test",
        "docker",
    }

    @classmethod
    def max_retries(cls, tool_name: str) -> int:
        return cls.MAX_RETRIES.get(
            tool_name,
            cls.MAX_RETRIES["default"],
        )

    @classmethod
    def is_skippable(cls, tool_name: str) -> bool:
        return tool_name in cls.SKIPPABLE_TOOLS


def handle_node_failure(
    state: AgentState,
    failed_node: NodeResult,
    tool_name: str = "default",
) -> Tuple[RecoveryAction, AgentState]:
    """
    处理单个 graph node 执行失败。

    Returns:
        (RecoveryAction, AgentState)
    """

    node_id = failed_node.node_id
    max_retries = NodeFailurePolicy.max_retries(tool_name)

    # 标记 Agent 进入修复态
    state.status = AgentStatus.REPAIR
    state.current_node = node_id
    state.last_error = failed_node.error
    state.updated_at = _now()

    # 更新 node result
    failed_node.status = NodeStatus.FAILED
    failed_node.retry_count += 1
    failed_node.finished_at = _now()

    state.node_results[node_id] = failed_node

    # 保留全局 retry_count，方便外层观测
    state.retry_count = failed_node.retry_count

    _log_failure(
        "node_failure",
        (
            f"node={node_id}, tool={tool_name}, "
            f"retry={failed_node.retry_count}/{max_retries}, "
            f"error={failed_node.error}"
        ),
    )

    save_checkpoint(state)

    if failed_node.retry_count <= max_retries:
        print(
            f"[Recovery] Node '{node_id}' failed. "
            f"Retry {failed_node.retry_count}/{max_retries}"
        )
        return RecoveryAction.RETRY, state

    if NodeFailurePolicy.is_skippable(tool_name):
        print(
            f"[Recovery] Node '{node_id}' exceeded retries. "
            f"Skipping."
        )

        failed_node.status = NodeStatus.SKIPPED
        failed_node.finished_at = _now()

        state.node_results[node_id] = failed_node
        state.retry_count = 0
        state.last_error = None
        state.status = AgentStatus.RUNNING
        state.updated_at = _now()

        save_checkpoint(state)

        return RecoveryAction.SKIP, state

    print(
        f"[Recovery] Node '{node_id}' exceeded retries. "
        f"Aborting runtime."
    )

    state.status = AgentStatus.FAILED
    state.success = False
    state.finished_at = _now()
    state.updated_at = _now()

    save_checkpoint(state)

    return RecoveryAction.ABORT, state


# =========================================================
# 3. ROLLBACK STRATEGY
# =========================================================

def list_rollback_points() -> List[Dict]:
    """
    列出所有可回滚快照。

    兼容：
      - step_1.json
      - node_xxx.json
    """

    points = []

    for filename in list_snapshots():
        snapshot_id = (
            filename
            .replace(".json", "")
            .replace("step_", "")
            .replace("node_", "")
        )

        points.append(
            {
                "snapshot_id": snapshot_id,
                "file": filename,
            }
        )

    return points


def rollback_to_node(
    state: AgentState,
    target_node: str,
) -> AgentState:
    """
    回滚到指定 graph node。

    注意：
    这里不直接恢复文件系统，只恢复 runtime state。
    如果你后续的 snapshot 里包含文件系统状态，
    可以在这里接入 load_snapshot / restore_snapshot。
    """

    if not target_node:
        raise ValueError("target_node cannot be empty")

    print(
        f"[Recovery] Rolling back from node "
        f"{state.current_node} → {target_node}"
    )

    # 删除 target_node 之后的 node result
    # 简化策略：只保留 target_node 之前已经 completed/skipped 的结果。
    # 如果需要严格 DAG 顺序，建议由 ExecutionGraph 提供 topological index。
    if target_node in state.node_results:
        target_seen = False
        new_results = {}

        for node_id, result in state.node_results.items():
            if node_id == target_node:
                target_seen = True
                break

            new_results[node_id] = result

        if not target_seen:
            raise ValueError(f"target_node not found: {target_node}")

        state.node_results = new_results

    state.current_node = target_node
    state.status = AgentStatus.REPAIR
    state.retry_count = 0
    state.last_output = None
    state.last_error = None
    state.success = False
    state.updated_at = _now()

    # 清理 target_node 之后的 snapshot
    # 当前只能做 best-effort，因为 snapshot 文件名未必有拓扑顺序。
    for point in list_rollback_points():
        snapshot_id = point["snapshot_id"]

        if snapshot_id == target_node:
            continue

        # 保守策略：只删除明确包含 target_node 之后语义的快照
        # 如果后续 snapshot 命名是 node_{topo_index}_{node_id}.json，
        # 可以升级成严格顺序删除。
        if snapshot_id not in state.node_results:
            try:
                delete_snapshot(snapshot_id)
            except Exception as exc:
                _log_failure(
                    "snapshot_delete_failed",
                    f"snapshot={snapshot_id}, error={exc}",
                )

    _log_failure(
        "rollback",
        f"Rolled back to node {target_node}",
    )

    save_checkpoint(state)

    return state


# =========================================================
# 4. NODE HELPERS
# =========================================================

def mark_node_running(
    state: AgentState,
    node_id: str,
) -> AgentState:
    result = state.node_results.get(
        node_id,
        NodeResult(
            node_id=node_id,
            status=NodeStatus.PENDING,
        ),
    )

    result.status = NodeStatus.RUNNING
    result.started_at = result.started_at or _now()

    state.current_node = node_id
    state.status = AgentStatus.RUNNING
    state.node_results[node_id] = result
    state.updated_at = _now()

    save_checkpoint(state)

    return state


def mark_node_completed(
    state: AgentState,
    node_id: str,
    result_data=None,
) -> AgentState:
    result = state.node_results.get(
        node_id,
        NodeResult(
            node_id=node_id,
            status=NodeStatus.PENDING,
        ),
    )

    result.status = NodeStatus.COMPLETED
    result.result = result_data
    result.error = None
    result.finished_at = _now()

    state.node_results[node_id] = result
    state.current_node = node_id
    state.retry_count = 0
    state.last_output = result_data
    state.last_error = None
    state.status = AgentStatus.RUNNING
    state.updated_at = _now()

    save_checkpoint(state)

    return state


def mark_runtime_completed(
    state: AgentState,
) -> AgentState:
    state.status = AgentStatus.COMPLETED
    state.success = True
    state.finished_at = _now()
    state.updated_at = _now()

    save_checkpoint(state)

    return state