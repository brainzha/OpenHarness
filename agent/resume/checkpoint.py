"""
resume/checkpoint.py

Checkpoint Engine

将 AgentState + Memory Snapshot + Execution Metadata 序列化到磁盘。

新版：
- 不再使用 StepResult
- 不再使用 current_step / completed_steps / failed_steps
- 统一依赖 AgentState.to_dict() / AgentState.from_dict()
- Runtime 状态由 current_node + node_results 表示
"""

import json
import os
import time
from pathlib import Path
from typing import Dict, Optional
from agent.resume.serialization import to_jsonable
from .agent_state import AgentState


# =========================================================
# PATHS
# =========================================================

CHECKPOINT_DIR = Path("memory")
PROGRESS_FILE = CHECKPOINT_DIR / "progress.json"
SNAPSHOTS_DIR = CHECKPOINT_DIR / "snapshots"
CHECKPOINT_LOG_DIR = Path("logs/checkpoints")


# =========================================================
# HELPERS
# =========================================================

def _ensure_dirs():
    """确保 checkpoint 相关目录存在"""

    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    CHECKPOINT_LOG_DIR.mkdir(parents=True, exist_ok=True)


def _now() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


def _atomic_write(path: Path, payload: Dict):
    """
    原子写入：
    先写入临时文件，再 os.replace 到目标文件。
    避免进程崩溃导致 progress.json 半写入损坏。
    """
    safe_payload = to_jsonable(payload)

    tmp_path = path.with_suffix(path.suffix + ".tmp")

    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(
            safe_payload,
            f,
            ensure_ascii=False,
            indent=2,
        )

    os.replace(tmp_path, path)


def _safe_node_id(node_id: str) -> str:
    """
    用于生成 snapshot 文件名。
    避免 node_id 中出现路径分隔符或特殊字符。
    """

    if not node_id:
        return "none"

    return (
        node_id
        .replace("/", "_")
        .replace("\\", "_")
        .replace(":", "_")
        .replace(" ", "_")
    )


# =========================================================
# CHECKPOINT API
# =========================================================

def save_checkpoint(
    state: AgentState,
    memory_snapshot: Optional[Dict] = None,
    extra_metadata: Optional[Dict] = None,
):
    """
    保存当前 checkpoint。

    Args:
        state: 当前 AgentState
        memory_snapshot: 可选，memory 模块快照
        extra_metadata: 可选，执行环境元数据
    """

    _ensure_dirs()

    timestamp = _now()
    state.updated_at = timestamp

    payload = {
        "schema_version": "2.0",
        "saved_at": timestamp,
        "state": state.to_dict(),
        "memory_snapshot": memory_snapshot or {},
        "metadata": extra_metadata or {},
    }
    print(f"[Checkpoint]  save_checkpoint  ")
    # 主 checkpoint
    _atomic_write(PROGRESS_FILE, payload)

    # 历史快照
    node_id = _safe_node_id(state.current_node)
    snapshot_path = (
        SNAPSHOTS_DIR
        / f"snapshot_{timestamp}_{node_id}.json"
    )

    _atomic_write(snapshot_path, payload)

    # checkpoint history log
    log_entry = {
        "saved_at": timestamp,
        "session_id": state.session_id,
        "status": state.status.value,
        "current_node": state.current_node,
        "snapshot_file": str(snapshot_path),
    }

    log_file = CHECKPOINT_LOG_DIR / "history.jsonl"

    with open(log_file, "a", encoding="utf-8") as f:
        f.write(
            json.dumps(
                log_entry,
                ensure_ascii=False,
            )
            + "\n"
        )

    print(
        f"[Checkpoint] Saved at node "
        f"{state.current_node or 'none'} → {PROGRESS_FILE}"
    )


def load_checkpoint() -> Optional[Dict]:
    """
    加载最近一次 checkpoint payload。
    """

    if not PROGRESS_FILE.exists():
        return None

    if PROGRESS_FILE.stat().st_size == 0:
        print("[Checkpoint] progress.json is empty, ignoring.")
        return None

    try:
        with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
            payload = json.load(f)

    except json.JSONDecodeError as exc:
        print(f"[Checkpoint] progress.json is corrupted: {exc}")
        return None

    state_data = payload.get("state", {})
    current_node = state_data.get("current_node", "")

    print(
        f"[Checkpoint] Loaded checkpoint from node "
        f"{current_node or 'none'}"
    )

    return payload


def load_state_from_checkpoint() -> Optional[AgentState]:
    """
    加载并反序列化 AgentState。
    """

    payload = load_checkpoint()

    if payload is None:
        return None

    state_data = payload.get("state")

    if not isinstance(state_data, dict):
        print("[Checkpoint] Invalid checkpoint: missing state.")
        return None

    try:
        return AgentState.from_dict(state_data)

    except Exception as exc:
        print(f"[Checkpoint] Failed to restore AgentState: {exc}")
        return None


def has_checkpoint() -> bool:
    """
    是否存在有效 checkpoint。
    """

    return (
        PROGRESS_FILE.exists()
        and PROGRESS_FILE.stat().st_size > 0
    )


def delete_checkpoint():
    """
    删除主 checkpoint。
    任务完成后调用，避免下次误 resume。
    """

    if PROGRESS_FILE.exists():
        PROGRESS_FILE.unlink()
        print("[Checkpoint] Cleared progress.json")