import os

from typing import Dict, List, Any


class DiffEngine:
    """
    Production-grade Diff Engine

    职责：
    -----------------------------------
    1. snapshot vs workspace diff
    2. missing detection
    3. modified detection
    4. extra file detection
    """

    def __init__(
        self,
        registry,
        workspace: str,
    ):
        self.registry = registry
        self.workspace = workspace

    # =====================================================
    # PUBLIC
    # =====================================================

    def diff_step(
        self,
        step: int,
    ) -> Dict[str, Any]:
        """
        对比：

        expected workspace snapshot
            VS
        actual workspace
        """

        expected_files = (
            self.registry
            .build_workspace_snapshot(step)
        )

        actual_files = self._scan_workspace()

        missing = []
        modified = []
        extra = []

        # ==========================================
        # missing / modified
        # ==========================================

        for path, info in expected_files.items():
            expected_hash = info["hash"]

            # --------------------------------------
            # missing
            # --------------------------------------

            if not os.path.exists(path):

                missing.append(path)

                continue

            # --------------------------------------
            # modified
            # --------------------------------------

            current_hash = self.registry._hash(path)

            if current_hash != expected_hash:

                modified.append(path)

        # ==========================================
        # extra
        # ==========================================

        for path in actual_files:

            if path not in expected_files:

                extra.append(path)

        # ==========================================
        # result
        # ==========================================

        ok = (
            not missing
            and not modified
            and not extra
        )

        return {
            "ok": ok,

            "missing": missing,
            "modified": modified,
            "extra": extra,

            "expected_files": list(
                expected_files.keys()
            ),

            "actual_files": actual_files,
        }

    # =====================================================
    # WORKSPACE SCAN
    # =====================================================

    def _scan_workspace(
        self,
    ) -> List[str]:
        """
        扫描当前 workspace
        """

        results = []

        for root, _, files in os.walk(
            self.workspace
        ):

            for f in files:

                results.append(
                    os.path.join(root, f)
                )

        return results