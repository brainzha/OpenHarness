import json
import os
import time
from typing import Any, Dict, Optional


class MemoryStore:
    """
    Long-term Memory
    负责跨任务的持久化记忆，与 resume 模块分工：
      - resume  → 当前任务的执行状态、步骤、checkpoint
      - MemoryStore → 任务目标、上下文摘要、跨任务 KV 记忆
    """

    def __init__(self, path: str):
        self.path = path
        if not os.path.exists(path):
            self._write(self._empty())

    # ─────────────────────────────────────────
    # 目标
    # ─────────────────────────────────────────

    def set_goal(self, goal: str):
        data = self._read()
        data["goal"] = goal
        data["updated_at"] = self._now()
        self._write(data)

    def get_goal(self) -> str:
        return self._read().get("goal", "")

    # ─────────────────────────────────────────
    # 上下文摘要（长任务压缩后的记忆）
    # ─────────────────────────────────────────

    def set_summary(self, summary: str):
        data = self._read()
        data["context_summary"] = summary
        data["updated_at"] = self._now()
        self._write(data)

    def get_summary(self) -> str:
        return self._read().get("context_summary", "")

    # ─────────────────────────────────────────
    # 通用 KV 存储（跨任务积累的知识）
    # ─────────────────────────────────────────

    def set(self, key: str, value: Any):
        """写入一个 KV 记忆条目"""
        data = self._read()
        data["kv"][key] = {
            "value": value,
            "updated_at": self._now(),
        }
        data["updated_at"] = self._now()
        self._write(data)

    def get(self, key: str, default: Any = None) -> Any:
        """读取一个 KV 条目，不存在则返回 default"""
        entry = self._read().get("kv", {}).get(key)
        if entry is None:
            return default
        return entry["value"]

    def delete(self, key: str):
        """删除一个 KV 条目"""
        data = self._read()
        data["kv"].pop(key, None)
        self._write(data)

    # ─────────────────────────────────────────
    # 快照（供 resume 模块调用）
    # ─────────────────────────────────────────

    def snapshot(self) -> Dict:
        """返回当前全量记忆，用于写入 checkpoint"""
        return self._read()

    def restore(self, snapshot: Dict):
        """从 checkpoint 中的 memory_snapshot 恢复记忆"""
        if snapshot:
            self._write(snapshot)

    # ─────────────────────────────────────────
    # 清理
    # ─────────────────────────────────────────

    def clear(self):
        """任务完成后清空，准备下一个任务"""
        self._write(self._empty())

    # ─────────────────────────────────────────
    # 内部工具
    # ─────────────────────────────────────────

    def _empty(self) -> Dict:
        return {
            "goal": "",
            "context_summary": "",
            "kv": {},
            "created_at": self._now(),
            "updated_at": self._now(),
        }

    def _read(self) -> Dict:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                content = f.read().strip()
            if not content:
                return self._empty()
            return json.loads(content)
        except (json.JSONDecodeError, FileNotFoundError):
            empty = self._empty()
            self._write(empty)
            return empty

    def _write(self, data: Dict):
        # 原子写入，防止写到一半崩溃导致文件损坏
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    @staticmethod
    def _now() -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%S")