import os
import json
import time
import hashlib
from typing import Dict, List, Optional


class FileRegistry:
    """
    FileRegistry

    职责：
    1. 记录每个 step 生成的文件（step -> files）
    2. 保存文件内容 hash（检测删除 / 修改）
    3. 启动时校验文件一致性（verify）
    4. 支持 ResumeManager 自动回滚（rollback）
    5. 支持 bootstrap（已有项目初始化接管）
    6. 持久化到 runtime/file_registry.json

    推荐结构：

    {
      "version": "1.0",
      "workspace": "./webapp",
      "steps": {
        "0": {
          "files": {
            "./webapp/src/main.ts": "sha256..."
          },
          "meta": {
            "bootstrap": true,
            "created_at": "2026-04-29T09:30:00",
            "source": "workspace_scan"
          }
        }
      }
    }
    """

    def __init__(
        self,
        registry_path: str = "runtime/file_registry.json",
        workspace: str = "./webapp"
    ):
        self.registry_path = registry_path
        self.workspace = workspace

        self.data: Dict = {
            "version": "1.0",
            "workspace": workspace,
            "steps": {}
        }

        self.load()

    # =========================================================
    # Public API
    # =========================================================

    def is_empty(self) -> bool:
        """
        判断 registry 是否为空（首次接入）
        """
        return len(self.data.get("steps", {})) == 0

    def record(
        self,
        step: int,
        files: List[str],
        bootstrap: bool = False,
        source: str = "step_execution"
    ) -> None:
        """
        记录某个 step 的文件快照

        Args:
            step: step index
            files: 文件列表
            bootstrap: 是否为 bootstrap 初始化
            source: 来源（workspace_scan / step_execution）
        """
        step_key = str(step)

        valid_files = {}

        for file_path in files:
            if os.path.exists(file_path):
                valid_files[file_path] = self._hash(file_path)

        self.data["steps"][step_key] = {
            "files": valid_files,
            "meta": {
                "bootstrap": bootstrap,
                "created_at": time.strftime(
                    "%Y-%m-%dT%H:%M:%S"
                ),
                "source": source
            }
        }

        self.save()

        print(
            f"[FileRegistry] Recorded step={step}, "
            f"files={len(valid_files)}, "
            f"bootstrap={bootstrap}"
        )

    def bootstrap_from_workspace(
        self,
        root: Optional[str] = None
    ) -> None:
        """
        初始化已有项目（历史文件接管）

        将整个 workspace 扫描为：
            step = 0
            bootstrap = True
        """
        root = root or self.workspace

        files = []

        for r, _, fs in os.walk(root):
            for f in fs:
                path = os.path.join(r, f)
                files.append(path)

        self.record(
            step=0,
            files=files,
            bootstrap=True,
            source="workspace_scan"
        )

        print(
            "[FileRegistry] Bootstrap completed"
        )

    def verify(self, step: int) -> bool:
        """
        校验某个 step 的文件是否仍然一致

        Returns:
            True  -> 文件完整
            False -> 文件缺失 / hash 不一致
        """
        step_key = str(step)

        steps = self.data.get("steps", {})

        if step_key not in steps:
            print(
                f"[FileRegistry] Step {step} not found"
            )
            return False

        step_data = steps[step_key]
        expected_files = step_data.get("files", {})
        meta = step_data.get("meta", {})

        for file_path, old_hash in expected_files.items():
            if not os.path.exists(file_path):
                print(
                    f"[FileRegistry] Missing file: {file_path}"
                )
                return False

            current_hash = self._hash(file_path)

            if current_hash != old_hash:
                print(
                    f"[FileRegistry] Hash mismatch: {file_path}"
                )
                return False

        if meta.get("bootstrap"):
            print(
                f"[FileRegistry] Step {step} "
                f"is bootstrap baseline"
            )

        return True

    def verify_all(self) -> Optional[int]:
        """
        全量校验

        Returns:
            None -> 全部正常
            int  -> 第一个损坏的 step
        """
        steps = self.data.get("steps", {})

        sorted_steps = sorted(
            steps.keys(),
            key=lambda x: int(x)
        )

        for step_key in sorted_steps:
            step = int(step_key)

            if not self.verify(step):
                print(
                    f"[FileRegistry] Corruption detected "
                    f"at step={step}"
                )
                return step

        print(
            "[FileRegistry] All steps verified successfully"
        )
        return None

    def has_step(self, step: int) -> bool:
        """
        判断 step 是否存在
        """
        return str(step) in self.data.get("steps", {})

    def remove_step(self, step: int) -> None:
        """
        删除某个 step 的记录
        """
        step_key = str(step)

        if self.has_step(step):
            del self.data["steps"][step_key]
            self.save()

            print(
                f"[FileRegistry] Removed step={step}"
            )

    def clear_after_step(self, step: int) -> None:
        """
        清除 step 之后的所有记录

        示例：
            step=3
            删除 4,5,6...
        """
        steps = self.data.get("steps", {})
        keys_to_delete = []

        for step_key in steps.keys():
            if int(step_key) > step:
                keys_to_delete.append(step_key)

        for key in keys_to_delete:
            del self.data["steps"][key]

        self.save()

        print(
            f"[FileRegistry] Cleared all steps "
            f"after step={step}"
        )

    # =========================================================
    # Persistence
    # =========================================================

    def save(self) -> None:
        """
        保存到磁盘
        """
        os.makedirs(
            os.path.dirname(self.registry_path),
            exist_ok=True
        )

        with open(
            self.registry_path,
            "w",
            encoding="utf-8"
        ) as f:
            json.dump(
                self.data,
                f,
                indent=2,
                ensure_ascii=False
            )

    def load(self) -> None:
        """
        从磁盘加载
        """
        if not os.path.exists(self.registry_path):
            return

        try:
            with open(
                self.registry_path,
                "r",
                encoding="utf-8"
            ) as f:
                self.data = json.load(f)

        except Exception as e:
            print(
                f"[FileRegistry] Load failed: {str(e)}"
            )

    # =========================================================
    # Internal
    # =========================================================

    def _hash(self, file_path: str) -> str:
        """
        计算文件 sha256 hash
        """
        sha = hashlib.sha256()

        with open(file_path, "rb") as f:
            while True:
                chunk = f.read(8192)
                if not chunk:
                    break
                sha.update(chunk)

        return sha.hexdigest()
    
    def get_latest_valid_step(self) -> int:
        """
        返回最新一个“完整且未损坏”的 step
        """

        steps = self.data.get("steps", {})

        if not steps:
            return 0

        valid_steps = []

        for step_key in sorted(steps.keys(), key=lambda x: int(x)):
            step = int(step_key)

            # step 必须完整可验证
            ok, _ = self.verify(step)

            if ok:
                valid_steps.append(step)
            else:
                break  # ❗ 一旦坏掉，后面都不可信

        if not valid_steps:
            return 0

        return max(valid_steps)
    
    def get_corrupted_step(self) -> Optional[int]:
        """
        返回第一个损坏的 step
        """

        steps = self.data.get("steps", {})

        for step_key in sorted(steps.keys(), key=lambda x: int(x)):
            step = int(step_key)

            if not self.verify(step):
                return step

        return None