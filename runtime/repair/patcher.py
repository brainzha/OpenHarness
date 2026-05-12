# runtime/repair/patcher.py

from typing import Any, Dict, List, Optional


class RepairPatcher:
    """
    应用修复补丁。

    files:
        永远相对于 workspace_root 写入，例如：
        workspace_root="./webapp"
        path="src/App.tsx"
        => "./webapp/src/App.tsx"

    commands:
        使用传入 cwd 执行，例如：
        cwd="."
        command="npm install --prefix ./webapp"
    """

    def __init__(self, sandbox, workspace_root: str = "./webapp"):
        self.sandbox = sandbox
        self.workspace_root = workspace_root

    def apply_patch(
        self,
        patch: Dict[str, Any],
        cwd: str = ".",
    ) -> Dict[str, Any]:
        validation_error = self._validate_patch(patch)
        if validation_error:
            return {
                "success": False,
                "error": validation_error,
                "summary": patch.get("summary", "") if isinstance(patch, dict) else "",
                "results": [],
            }

        files = patch.get("files", [])
        commands = patch.get("commands", [])
        results = []

        if files:
            file_result = self._apply_files(files)
            results.append(file_result)

            if not file_result.get("success"):
                return {
                    "success": False,
                    "error": file_result.get("error", "apply files failed"),
                    "summary": patch.get("summary", ""),
                    "results": results,
                    "files": file_result.get("files", []),
                }

        for command in commands:
            command_result = self._apply_command(
                command=command,
                cwd=cwd,
            )
            results.append(command_result)

            if not command_result.get("success"):
                return {
                    "success": False,
                    "error": command_result.get("error", "repair command failed"),
                    "summary": patch.get("summary", ""),
                    "results": results,
                    "files": self._patch_file_paths(files),
                    "commands": commands,
                }

        return {
            "success": True,
            "summary": patch.get("summary", ""),
            "files": self._patch_file_paths(files),
            "commands": commands,
            "results": results,
        }

    def _apply_files(
        self,
        files: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        normalized_files = []

        for item in files:
            path = item["path"]
            content = item["content"]

            resolved_path = self._resolve_workspace_path(path)

            normalized_files.append(
                {
                    "path": resolved_path,
                    "content": content,
                }
            )

        result = self._sandbox_apply(
            {
                "type": "bash",
                "command": "",
                "cwd": ".",  # 写文件固定从项目根目录执行
                "files": normalized_files,
            }
        )

        if result.get("returncode", 0) != 0:
            return {
                "success": False,
                "error": self._extract_error(result) or "write repair files failed",
                "files": [f["path"] for f in normalized_files],
                "result": result,
            }

        return {
            "success": True,
            "files": [f["path"] for f in normalized_files],
            "result": result,
        }

    def _apply_command(
        self,
        command: str,
        cwd: str,
    ) -> Dict[str, Any]:
        command = command.strip()

        if not command:
            return {
                "success": True,
                "command": command,
                "message": "skip empty command",
            }

        result = self._sandbox_apply(
            {
                "type": "bash",
                "command": command,
                "cwd": cwd,
                "files": [],
            }
        )

        if result.get("returncode", 1) != 0:
            return {
                "success": False,
                "command": command,
                "error": self._extract_error(result) or "repair command failed",
                "result": result,
            }

        return {
            "success": True,
            "command": command,
            "result": result,
        }

    def _validate_patch(self, patch: Dict[str, Any]) -> Optional[str]:
        if not isinstance(patch, dict):
            return "patch must be dict"

        files = patch.get("files", [])
        commands = patch.get("commands", [])

        if files is None:
            return "patch.files cannot be None"

        if commands is None:
            return "patch.commands cannot be None"

        if not isinstance(files, list):
            return "patch.files must be list"

        if not isinstance(commands, list):
            return "patch.commands must be list"

        for item in files:
            if not isinstance(item, dict):
                return f"patch file item must be dict: {item}"

            path = item.get("path")
            if not path or not isinstance(path, str):
                return f"patch file missing valid path: {item}"

            if item.get("content") is None:
                return f"patch file missing content: {path}"

        for command in commands:
            if not isinstance(command, str):
                return f"patch command must be string: {command}"

        return None

    def _patch_file_paths(self, files: List[Dict[str, Any]]) -> List[str]:
        return [
            self._resolve_workspace_path(item["path"])
            for item in files
            if isinstance(item, dict) and item.get("path")
        ]

    def _resolve_workspace_path(self, path: str) -> str:
        normalized = self._normalize_path(path)

        workspace = self.workspace_root.replace("\\", "/").strip().rstrip("/")
        if workspace.startswith("./"):
            workspace = workspace[2:]

        if normalized.startswith(workspace + "/"):
            return normalized

        return f"{workspace}/{normalized}"

    def _normalize_path(self, path: str) -> str:
        normalized = str(path).replace("\\", "/").strip().lstrip("/")

        if normalized.startswith("./"):
            normalized = normalized[2:]

        if normalized.startswith("webapp/"):
            normalized = normalized[len("webapp/"):]

        return normalized

    def _sandbox_apply(self, action: Dict[str, Any]) -> Dict[str, Any]:
        res = self.sandbox.apply(action)
        return self._to_dict(res)

    def _to_dict(self, res) -> Dict[str, Any]:
        if hasattr(res, "to_dict"):
            return res.to_dict()

        if isinstance(res, dict):
            return res

        return {
            "returncode": getattr(res, "returncode", 1),
            "stdout": getattr(res, "stdout", ""),
            "stderr": getattr(res, "stderr", ""),
            "message": getattr(res, "message", ""),
        }

    def _extract_error(self, result: Dict[str, Any]) -> str:
        return "\n".join(
            part
            for part in [
                result.get("stderr", ""),
                result.get("stdout", ""),
                result.get("message", ""),
            ]
            if part
        )