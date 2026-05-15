import os
from typing import Dict


class RestoreEngine:
    """
    Git-like restore engine

    职责：
    - restore missing / modified files
    - rollback to snapshot version
    """

    def __init__(self, registry, workspace: str = "./webapp"):
        self.registry = registry
        self.workspace = workspace

    # =========================================================
    # public API
    # =========================================================

    def recover(self, step: int, diff: Dict[str, list]) -> None:
        """
        执行恢复
        """

        print(f"[RestoreEngine] recovering step={step}")

        self._restore_modified(step, diff.get("modified", []))
        self._handle_missing(step, diff.get("missing", []))

    # =========================================================
    # recovery logic
    # =========================================================

    def _restore_modified(self, step: int, files: list):
        """
        用 snapshot 回滚修改文件
        """

        for f in files:
            snapshot_path = self._snapshot_path(step, f)

            if os.path.exists(snapshot_path):
                self._copy(snapshot_path, f)

                #print(f"[Restore] restored modified file: {f}")
            else:
                pass
                #print(f"[Restore] missing snapshot for: {f}")

    def _handle_missing(self, step: int, files: list):
        """
        missing file：只能提示或从 snapshot 恢复（如果存在）
        """

        for f in files:
            snapshot_path = self._snapshot_path(step, f)

            if os.path.exists(snapshot_path):
                self._copy(snapshot_path, f)
                #print(f"[Restore] recovered missing file: {f}")
            else:
                pass
                #print(f"[Restore] cannot recover missing file: {f}")

    # =========================================================
    # utils
    # =========================================================

    def _snapshot_path(self, step: int, file_path: str) -> str:
        """
        snapshot 目录结构：
        .snapshots/{step}/webapp/xxx.ts
        """
        return os.path.join(
            self.workspace,
            ".snapshots",
            str(step),
            file_path
        )

    def _copy(self, src: str, dst: str):
        os.makedirs(os.path.dirname(dst), exist_ok=True)

        with open(src, "rb") as f1, open(dst, "wb") as f2:
            f2.write(f1.read())