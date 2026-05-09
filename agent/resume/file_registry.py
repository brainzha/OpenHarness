import os
import json
import time
import hashlib

from typing import Dict, List, Optional, Any
from datetime import datetime, timezone

class FileRegistry:
    """
    Production-grade Snapshot Registry

    职责：
    -----------------------------------
    1. 管理 step snapshots
    2. 文件 hash persistence
    3. workspace integrity verification
    4. rollback support
    5. bootstrap existing workspace
    """

    VERSION = "2.0"

    # =====================================================
    # INIT
    # =====================================================

    def __init__(
        self,
        registry_path: str,
        workspace: str,
    ):
        self.registry_path = registry_path
        self.workspace = workspace

        self.data = {
            "version": self.VERSION,
            "workspace": workspace,
            "steps": {},
        }
        
        self.load()

    # =====================================================
    # STEP APIs
    # =====================================================

    def get_all_steps(self) -> List[int]:
        """
        返回所有 step（升序）
        """

        return sorted(
            [
                int(k)
                for k in self.data
                .get("steps", {})
                .keys()
            ]
        )

    def build_workspace_snapshot(
        self,
        step: int,
    ) -> Dict:
        """
        构建 cumulative workspace snapshot

        含义：
        -----------------------------------
        step=3

        最终返回：

        step0 + step1 + step2 + step3
        的完整文件视图

        Returns:
            {
                "src/App.tsx": {
                    "hash": "...",
                    "updated_at": ...
                }
            }
        """

        snapshot = {}

        for s in self.get_all_steps():

            # 只累计到目标 step
            if s > step:
                break

            step_data = (
                self.data
                .get("steps", {})
                .get(str(s), {})
            )

            files = step_data.get(
                "files",
                {}
            )

            # 后面的 step 会覆盖前面的文件
            snapshot.update(files)

        return snapshot
    
    def get_latest_step(self) -> int:
        """
        返回最新 step
        """

        steps = self.get_all_steps()

        if not steps:
            return 0

        return max(steps)

    def has_step(
        self,
        step: int,
    ) -> bool:
        return str(step) in self.data.get(
            "steps",
            {}
        )

    # =====================================================
    # RECORD
    # =====================================================

    def record(
        self,
        step: int,
        files: List[str],
        bootstrap: bool = False,
        source: str = "step_execution",
    ):
        """
        保存 step snapshot
        """

        snapshot = {}

        for path in files:

            if not os.path.exists(path):
                continue

            snapshot[path] = {
                "hash": self._hash(path),
                "updated_at": time.strftime(
                    "%Y-%m-%dT%H:%M:%S"
                ),
            }

        self.data["steps"][str(step)] = {
            "files": snapshot,
            "meta": {
                "bootstrap": bootstrap,
                "source": source,
                "created_at": time.strftime(
                    "%Y-%m-%dT%H:%M:%S"
                ),
            },
        }

        self.save()

        print(
            f"[Registry] recorded "
            f"step={step}, "
            f"files={len(snapshot)}"
        )

    # =====================================================
    # BOOTSTRAP
    # =====================================================

    def bootstrap_from_workspace(
        self,
        root: Optional[str] = None,
    ):
        """
        接管已有 workspace
        """

        root = root or self.workspace

        files = []

        for r, _, fs in os.walk(root):

            for f in fs:

                files.append(
                    os.path.join(r, f)
                )

        self.record(
            step=0,
            files=files,
            bootstrap=True,
            source="workspace_scan",
        )

        print(
            "[Registry] bootstrap completed"
        )

    # =====================================================
    # VERIFY
    # =====================================================

    def verify_step(
        self,
        step: int,
    ) -> Dict[str, Any]:
        """
        校验 step snapshot

        Returns:
        {
            "ok": bool,
            "missing": [],
            "modified": [],
        }
        """

        result = {
            "ok": True,
            "missing": [],
            "modified": [],
        }

        step_data = self.data.get(
            "steps",
            {}
        ).get(str(step))

        if not step_data:

            result["ok"] = False

            return result

        files = step_data.get(
            "files",
            {}
        )

        for path, info in files.items():

            # ---------------------------------
            # missing
            # ---------------------------------

            if not os.path.exists(path):

                result["missing"].append(
                    path
                )

                result["ok"] = False

                continue

            # ---------------------------------
            # modified
            # ---------------------------------

            current_hash = self._hash(path)

            if current_hash != info["hash"]:

                result["modified"].append(
                    path
                )

                result["ok"] = False

        return result

    # =====================================================
    # GLOBAL VERIFY
    # =====================================================

    def verify_all(
        self,
    ) -> Optional[Dict[str, Any]]:
        """
        返回第一个损坏 step
        """

        for step in self.get_all_steps():

            result = self.verify_step(step)

            if not result["ok"]:

                print(
                    f"[Registry] corruption "
                    f"detected at step={step}"
                )

                return {
                    "step": step,
                    "result": result,
                }

        print(
            "[Registry] workspace verified"
        )

        return None

    # =====================================================
    # VALID STEP
    # =====================================================

    def get_latest_valid_step(
        self,
    ) -> int:
        """
        获取最新完整 step
        """

        valid = []

        for step in self.get_all_steps():

            result = self.verify_step(step)

            if result["ok"]:
                valid.append(step)

            else:
                break

        if not valid:
            return 0

        return max(valid)

    # =====================================================
    # CLEAR
    # =====================================================

    def clear_after_step(
        self,
        step: int,
    ):
        """
        删除 step 后的所有 snapshots
        """

        steps = self.data.get(
            "steps",
            {}
        )

        delete_keys = []

        for k in steps.keys():

            if int(k) > step:
                delete_keys.append(k)

        for k in delete_keys:
            del steps[k]

        self.save()

        print(
            f"[Registry] cleared "
            f"after step={step}"
        )

    # =====================================================
    # REMOVE
    # =====================================================

    def remove_step(
        self,
        step: int,
    ):
        """
        删除 step
        """

        if self.has_step(step):

            del self.data["steps"][str(step)]

            self.save()

    # =====================================================
    # EMPTY
    # =====================================================

    def is_empty(self) -> bool:
        return (
            len(
                self.data.get(
                    "steps",
                    {}
                )
            )
            == 0
        )

    # =====================================================
    # SAVE / LOAD
    # =====================================================

    def save(self):

        os.makedirs(
            os.path.dirname(
                self.registry_path
            ),
            exist_ok=True,
        )

        with open(
            self.registry_path,
            "w",
            encoding="utf-8",
        ) as f:

            json.dump(
                self.data,
                f,
                indent=2,
                ensure_ascii=False,
            )

    def load(self):

        if not os.path.exists(
            self.registry_path
        ):
            return

        try:

            with open(
                self.registry_path,
                "r",
                encoding="utf-8",
            ) as f:

                self.data = json.load(f)

        except Exception as e:

            print(
                f"[Registry] load failed: {e}"
            )

    # =====================================================
    # INTERNAL
    # =====================================================

    def _hash(
        self,
        path: str,
    ) -> str:
        """
        sha256
        """

        sha = hashlib.sha256()

        with open(path, "rb") as f:

            while True:

                chunk = f.read(8192)

                if not chunk:
                    break

                sha.update(chunk)

        return sha.hexdigest()
    
    def _now_iso(self) -> str:
        """
        UTC ISO8601 timestamp
        """
        return (
            datetime.now(timezone.utc)
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z")
        )