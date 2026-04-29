import os
from typing import Dict, List, Any


class DiffEngine:
    """
    Git-like diff engine

    职责：
    - 对比 registry snapshot vs filesystem
    - 输出 missing / modified / extra
    """

    def __init__(self, registry, workspace: str = "./webapp"):
        self.registry = registry
        self.workspace = workspace

    # =========================================================
    # public API
    # =========================================================

    def diff_step(self, step: int) -> Dict[str, List[str]]:
        """
        对比某个 step 的文件状态
        """

        step_data = self._get_step(step)
        if not step_data:
            return {
                "missing": [],
                "modified": [],
                "extra": []
            }

        expected_files = step_data.get("files", {})

        missing = []
        modified = []

        # 1. check missing / modified
        for path, old_hash in expected_files.items():

            if not os.path.exists(path):
                missing.append(path)
                continue

            current_hash = self.registry._hash(path)

            if current_hash != old_hash:
                modified.append(path)

        # 2. optional: detect extra files (轻量实现)
        actual_files = self._scan_workspace()

        extra = [
            f for f in actual_files
            if f not in expected_files
        ]

        return {
            "missing": missing,
            "modified": modified,
            "extra": extra
        }

    # =========================================================
    # helpers
    # =========================================================

    def _get_step(self, step: int) -> Dict:
        return self.registry.data["steps"].get(str(step), {})

    def _scan_workspace(self) -> List[str]:
        """
        扫描 workspace 当前所有文件
        """
        files = []

        for root, _, fs in os.walk(self.workspace):
            for f in fs:
                files.append(os.path.join(root, f))

        return files