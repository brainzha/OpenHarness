"""
resume/snapshot.py

Runtime Snapshot
保存运行时的"中间状态"：工具输出、临时上下文、验证结果、环境状态。
与 checkpoint 的区别：
  - checkpoint = AgentState 级别，任务粒度的持久化
  - snapshot   = step 级别，单步执行的中间产物，粒度更细
"""

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

SNAPSHOTS_DIR = Path("memory/snapshots")


def _ensure_dir():
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)


# ─────────────────────────────────────────────
# 数据结构
# ─────────────────────────────────────────────

class RuntimeSnapshot:
    """单步运行时快照"""

    def __init__(self, step_id: str, session_id: str = ""):
        self.step_id = step_id
        self.session_id = session_id
        self.created_at = time.strftime("%Y-%m-%dT%H:%M:%S")

        self.tool_outputs: Dict[str, Any] = {}    # tool_name → output
        self.temp_context: Dict[str, Any] = {}    # 临时上下文变量
        self.validation_results: List[Dict] = []  # 每次验证的结果记录
        self.env_state: Dict[str, Any] = {}       # 环境快照（文件列表、env vars 等）

    def add_tool_output(self, tool_name: str, output: Any):
        """记录某个工具的输出"""
        self.tool_outputs[tool_name] = {
            "output": str(output),
            "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }

    def add_validation_result(self, passed: bool, detail: str, validator: str = ""):
        """追加一条验证结果"""
        self.validation_results.append({
            "passed": passed,
            "detail": detail,
            "validator": validator,
            "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        })

    def set_env_state(self, state: Dict):
        """保存当前环境状态（如工作目录文件列表）"""
        self.env_state = state

    def to_dict(self) -> Dict:
        return {
            "step_id": self.step_id,
            "session_id": self.session_id,
            "created_at": self.created_at,
            "tool_outputs": self.tool_outputs,
            "temp_context": self.temp_context,
            "validation_results": self.validation_results,
            "env_state": self.env_state,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "RuntimeSnapshot":
        snap = cls(step_id=data["step_id"], session_id=data.get("session_id", ""))
        snap.created_at = data.get("created_at", "")
        snap.tool_outputs = data.get("tool_outputs", {})
        snap.temp_context = data.get("temp_context", {})
        snap.validation_results = data.get("validation_results", [])
        snap.env_state = data.get("env_state", {})
        return snap


# ─────────────────────────────────────────────
# 持久化接口
# ─────────────────────────────────────────────

def save_snapshot(snapshot: RuntimeSnapshot):
    """
    把单步快照写到 memory/snapshots/step_{step_id}.json。
    文件名使用 step_id，方便按步骤索引和覆盖更新。
    """
    _ensure_dir()
    path = SNAPSHOTS_DIR / f"step_{snapshot.step_id}.json"

    tmp_path = path.with_suffix(".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(snapshot.to_dict(), f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, path)

    print(f"[Snapshot] Saved step snapshot → {path}")


def load_snapshot(step_id: str) -> Optional[RuntimeSnapshot]:
    """按 step_id 加载对应的运行时快照"""
    path = SNAPSHOTS_DIR / f"step_{step_id}.json"
    if not path.exists():
        return None

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return RuntimeSnapshot.from_dict(data)


def list_snapshots() -> List[str]:
    """列出所有已保存的 step 快照文件名（按名称排序）"""
    _ensure_dir()
    return sorted(p.name for p in SNAPSHOTS_DIR.glob("step_*.json"))


def delete_snapshot(step_id: str):
    """删除指定步骤的快照（例如该步骤成功完成后清理）"""
    path = SNAPSHOTS_DIR / f"step_{step_id}.json"
    if path.exists():
        path.unlink()


def capture_env_state(work_dir: str = ".") -> Dict:
    """
    采集当前环境状态：
    - 工作目录下的文件列表
    - 当前时间戳
    可以按需扩展（git status、env vars 等）
    """
    work_path = Path(work_dir)
    files = []
    if work_path.exists():
        files = [str(p.relative_to(work_path)) for p in work_path.rglob("*") if p.is_file()]

    return {
        "work_dir": str(work_path.resolve()),
        "files": files[:200],   # 最多记录 200 个文件，防止太大
        "captured_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
