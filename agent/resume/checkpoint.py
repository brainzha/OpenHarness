"""
resume/checkpoint.py

Checkpoint Engine
将 AgentState + Memory Snapshot + Execution Metadata 序列化到磁盘。
支持原子写入（先写临时文件再 rename），防止写到一半崩溃导致损坏。
"""

import json
import os
import shutil
import time
from pathlib import Path
from typing import Any, Dict, Optional

from .agent_state import AgentState


# 默认路径
CHECKPOINT_DIR = Path("memory")
PROGRESS_FILE = CHECKPOINT_DIR / "progress.json"
SNAPSHOTS_DIR = CHECKPOINT_DIR / "snapshots"
CHECKPOINT_LOG_DIR = Path("logs/checkpoints")


def _ensure_dirs():
    """确保相关目录存在"""
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    CHECKPOINT_LOG_DIR.mkdir(parents=True, exist_ok=True)


# ─────────────────────────────────────────────
# 序列化 / 反序列化
# ─────────────────────────────────────────────

def _state_to_dict(state: AgentState) -> Dict:
    """把 AgentState 转成可 JSON 序列化的 dict"""
    return {
        "goal": state.goal,
        "full_plan": state.full_plan,
        "current_step": state.current_step,
        "completed_steps": [
            {
                "step_id": s.step_id,
                "tool": s.tool,
                "status": s.status,
                "output": str(s.output) if s.output is not None else None,
                "error": s.error,
            }
            for s in state.completed_steps
        ],
        "failed_steps": [
            {
                "step_id": s.step_id,
                "tool": s.tool,
                "status": s.status,
                "output": str(s.output) if s.output is not None else None,
                "error": s.error,
            }
            for s in state.failed_steps
        ],
        "retry_count": state.retry_count,
        "max_retries": state.max_retries,
        "context_summary": state.context_summary,
        "last_output": str(state.last_output) if state.last_output is not None else None,
        "session_id": state.session_id,
        "created_at": state.created_at,
        "updated_at": state.updated_at,
    }


def _dict_to_state(data: Dict) -> AgentState:
    """把 JSON dict 还原为 AgentState"""
    from .agent_state import StepResult

    def _to_step(d: Dict) -> StepResult:
        return StepResult(
            step_id=d["step_id"],
            tool=d["tool"],
            status=d["status"],
            output=d.get("output"),
            error=d.get("error"),
        )

    state = AgentState(
        goal=data.get("goal", ""),
        full_plan=data.get("full_plan", []),
        current_step=data.get("current_step", 0),
        completed_steps=[_to_step(s) for s in data.get("completed_steps", [])],
        failed_steps=[_to_step(s) for s in data.get("failed_steps", [])],
        retry_count=data.get("retry_count", 0),
        max_retries=data.get("max_retries", 3),
        context_summary=data.get("context_summary", ""),
        last_output=data.get("last_output"),
        session_id=data.get("session_id", ""),
        created_at=data.get("created_at", ""),
        updated_at=data.get("updated_at", ""),
    )
    return state


# ─────────────────────────────────────────────
# 原子写入
# ─────────────────────────────────────────────

def _atomic_write(path: Path, data: Dict):
    """
    原子写入：先写到 .tmp 临时文件，写完后 rename。
    避免进程中途崩溃导致 JSON 损坏。
    """
    tmp_path = path.with_suffix(".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, path)  # rename 是原子操作


# ─────────────────────────────────────────────
# 对外接口
# ─────────────────────────────────────────────

def save_checkpoint(
    state: AgentState,
    memory_snapshot: Optional[Dict] = None,
    extra_metadata: Optional[Dict] = None,
):
    """
    保存当前 checkpoint 到 memory/progress.json。
    同时在 memory/snapshots/ 中保留一份带时间戳的版本快照。

    Args:
        state:           当前 AgentState
        memory_snapshot: 可选，memory 模块的快照 dict
        extra_metadata:  可选，附加元数据（如 git hash、环境变量等）
    """
    _ensure_dirs()

    timestamp = time.strftime("%Y%m%d_%H%M%S")

    payload = {
        "schema_version": "1.0",
        "saved_at": timestamp,
        "state": _state_to_dict(state),
        "memory_snapshot": memory_snapshot or {},
        "metadata": extra_metadata or {},
    }

    # 主 checkpoint 文件（原子写入）
    _atomic_write(PROGRESS_FILE, payload)

    # 同时保留历史快照，文件名带时间戳
    snapshot_path = SNAPSHOTS_DIR / f"snapshot_{timestamp}_{state.current_step}.json"
    _atomic_write(snapshot_path, payload)

    # 在 logs/checkpoints/ 追加一行记录
    log_entry = {
        "saved_at": timestamp,
        "session_id": state.session_id,
        "step": state.current_step,
        "snapshot_file": str(snapshot_path),
    }
    log_file = CHECKPOINT_LOG_DIR / "history.jsonl"
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(log_entry) + "\n")

    print(f"[Checkpoint] Saved at step {state.current_step} → {PROGRESS_FILE}")


def load_checkpoint() -> Optional[Dict]:
    """
    从 memory/progress.json 加载最近一次 checkpoint。

    Returns:
        完整的 payload dict，若不存在则返回 None。
    """
    if not PROGRESS_FILE.exists():
        return None

    # 文件存在但为空，直接视为无效
    if PROGRESS_FILE.stat().st_size == 0:
        print("[Checkpoint] progress.json is empty, ignoring.")
        return None
    
    with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
        payload = json.load(f)

    print(f"[Checkpoint] Loaded checkpoint {payload} from step {payload['state'].get('current_step', '?')}")
    return payload


def load_state_from_checkpoint() -> Optional[AgentState]:
    """
    直接返回反序列化后的 AgentState，省去调用方手动解析的步骤。
    """
    payload = load_checkpoint()
    if payload is None:
        return None
    return _dict_to_state(payload["state"])


def has_checkpoint() -> bool:
    """检查是否存在有效的 checkpoint 文件"""
    return PROGRESS_FILE.exists() and PROGRESS_FILE.stat().st_size > 0


def delete_checkpoint():
    """清除 checkpoint（任务完成后调用，避免下次误 resume）"""
    if PROGRESS_FILE.exists():
        PROGRESS_FILE.unlink()
        print("[Checkpoint] Cleared progress.json")
