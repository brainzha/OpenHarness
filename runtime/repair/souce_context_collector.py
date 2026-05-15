# runtime/repair/source_context_collector.py

import os
from typing import Dict, List, Optional


class SourceContextCollector:
    def __init__(self, workspace_root: str = "./webapp"):
        self.workspace_root = workspace_root

    def collect_by_plan(self, plan) -> Dict[str, str]:
        """
        根据 RepairPlan 收集源码上下文。
        兼容两种字段：
        - plan.seed_files
        - plan.target_files
        """
        seed_files = getattr(plan, "seed_files", None)

        if seed_files is None:
            seed_files = getattr(plan, "target_files", [])

        files = {}

        for path in seed_files:
            safe_path = self._normalize_path(path)
            content = self._read_file(safe_path)

            if content is not None:
                files[safe_path] = content

        return files

    def format_context(self, files: Dict[str, str]) -> str:
        if not files:
            return "<no related files found>"

        blocks = []

        for path, content in files.items():
            blocks.append(
                f"\n--- FILE: {path} ---\n{content}\n"
            )

        return "\n".join(blocks)

    def _read_file(self, path: str) -> Optional[str]:
        abs_path = self._safe_join(path)

        if not abs_path or not os.path.isfile(abs_path):
            return None

        try:
            with open(abs_path, "r", encoding="utf-8") as f:
                return f.read()
        except UnicodeDecodeError:
            return "<binary file skipped>"
        except Exception:
            return None

    def _normalize_path(self, path: str) -> str:
        path = str(path).replace("\\", "/").strip().lstrip("/")

        if path.startswith("./"):
            path = path[2:]

        if path.startswith("webapp/"):
            path = path[len("webapp/"):]

        return path

    def _safe_join(self, path: str) -> Optional[str]:
        root_abs = os.path.abspath(self.workspace_root)
        abs_path = os.path.abspath(os.path.join(root_abs, path))

        if not abs_path.startswith(root_abs):
            return None

        return abs_path
    
    import os


    def _normalize_path(self, path: str) -> str:
        """
        将：
        /abs/path/to/project/src/App.tsx
        ./src/App.tsx
        webapp/src/App.tsx

        统一转换成：
        src/App.tsx
        """

        path = str(path).replace("\\", "/").strip()

        workspace_root = os.path.abspath(self.workspace_root)
        workspace_root = workspace_root.replace("\\", "/")

        # 去掉 workspace_root 前缀
        if path.startswith(workspace_root):
            path = path[len(workspace_root):]

        path = path.lstrip("/")

        # 去掉 ./ 前缀
        if path.startswith("./"):
            path = path[2:]

        return path