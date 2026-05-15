from sandbox.executor import ActionExecutor
import os
from typing import Any, Dict, Optional


class Sandbox:
    """
    Sandbox 对外统一入口

    支持：
    1. 只执行命令
    2. 只写文件
    3. 先写文件，再执行命令
    4. precondition 跳过

    返回统一 dict：
    {
        "success": bool,
        "returncode": int,
        "stdout": str,
        "stderr": str,
        "message": str,
        "execution_log": list
    }
    """

    def __init__(self, use_docker=False, workspace_root="./webapp"):
        self.executor = ActionExecutor(use_docker)
        self.workspace_root = workspace_root

    def apply(self, action: dict) -> Dict[str, Any]:
        if not isinstance(action, dict):
            return self._error("action must be dict")

        validation_error = self._validate_action(action)
        if validation_error:
            return self._error(validation_error)

        precondition_result = self._check_precondition(action)
        if precondition_result is not None:
            return self._success(
                stdout=precondition_result,
                message="precondition skipped",
            )

        files = action.get("files") or []
        command = (action.get("command") or "").strip()
        cwd = action.get("cwd") or "."

        print(f"[Sandbox] files={len(files)}")
        print(f"[Sandbox] command={command}")
        print(f"[Sandbox] cwd={cwd}")

        execution_log = []
        stdout_parts = []
        stderr_parts = []

        for file_item in files:
            print(f"[Sandbox] file_item {file_item}")

            res = self.executor.execute_file(file_item, cwd)
            res_dict = self._to_dict(res)
            execution_log.append(res_dict)

            if not res_dict.get("success", False):
                stderr_parts.append(
                    res_dict.get("stderr")
                    or res_dict.get("message")
                    or "write file failed"
                )

                return self._error(
                    message="\n".join(filter(None, stderr_parts)),
                    stdout="\n".join(filter(None, stdout_parts)),
                    returncode=res_dict.get("returncode", 1),
                    execution_log=execution_log,
                )

            stdout_parts.append(
                res_dict.get("stdout")
                or res_dict.get("message")
                or ""
            )

        if not command:
            return self._success(
                stdout="\n".join(filter(None, stdout_parts)) or "files written",
                message="files written",
                execution_log=execution_log,
            )

        cmd_res = self.executor.execute_command(command, cwd)
        cmd_dict = self._to_dict(cmd_res)
        execution_log.append(cmd_dict)

        stdout_parts.append(cmd_dict.get("stdout", ""))

        if cmd_dict.get("stderr"):
            stderr_parts.append(cmd_dict.get("stderr", ""))

        returncode = cmd_dict.get("returncode", 1)

        if returncode != 0:
            return self._error(
                message="command failed",
                stdout="\n".join(filter(None, stdout_parts)),
                stderr="\n".join(filter(None, stderr_parts)),
                returncode=returncode,
                execution_log=execution_log,
            )

        return self._success(
            stdout="\n".join(filter(None, stdout_parts)),
            stderr="\n".join(filter(None, stderr_parts)),
            message="command executed",
            execution_log=execution_log,
        )

    def _validate_action(self, action):
        if action.get("type") != "bash":
            return f"Unsupported action type: {action.get('type')}"

        files = action.get("files") or []
        command = (action.get("command") or "").strip()

        if not files and not command:
            return "Missing command or files"

        if not isinstance(files, list):
            return "files must be list"

        return None

    def _check_precondition(self, action):
        precondition = action.get("precondition")
        if not precondition:
            return None

        if "path_not_exists" in precondition:
            path = self._resolve_path(precondition["path_not_exists"])
            if os.path.exists(path):
                return f"Skip: path already exists -> {path}"

        if "path_exists" in precondition:
            path = self._resolve_path(precondition["path_exists"])
            if not os.path.exists(path):
                return f"Skip: required path not found -> {path}"

        if "file_contains" in precondition:
            rule = precondition["file_contains"]
            path = self._resolve_path(rule.get("path", ""))
            keyword = rule.get("keyword")

            if path and keyword and os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()

                if keyword in content:
                    return f"Skip: keyword already exists '{keyword}' -> {path}"

        return None

    def _resolve_path(self, path):
        if not path:
            return path

        normalized = path.replace("\\", "/")

        if os.path.isabs(normalized):
            return normalized

        return os.path.normpath(os.path.join(".", normalized))

    def _success(
        self,
        stdout: str = "",
        stderr: str = "",
        message: str = "success",
        execution_log: Optional[list] = None,
    ) -> Dict[str, Any]:
        return {
            "success": True,
            "returncode": 0,
            "stdout": stdout or "",
            "stderr": stderr or "",
            "message": message,
            "execution_log": execution_log or [],
        }

    def _error(
        self,
        message: str,
        stdout: str = "",
        stderr: str = "",
        returncode: int = 1,
        execution_log: Optional[list] = None,
    ) -> Dict[str, Any]:
        return {
            "success": False,
            "returncode": returncode or 1,
            "stdout": stdout or "",
            "stderr": stderr or message or "",
            "message": message or "error",
            "execution_log": execution_log or [],
        }

    def _to_dict(self, res) -> Dict[str, Any]:
        if isinstance(res, dict):
            return res

        if hasattr(res, "to_dict"):
            return res.to_dict()

        returncode = getattr(res, "returncode", 0)

        return {
            "success": returncode == 0,
            "returncode": returncode,
            "stdout": getattr(res, "stdout", "") or "",
            "stderr": getattr(res, "stderr", "") or "",
            "message": getattr(res, "message", "") or "",
        }

    def get_workspace_tree(self):
        root_dir = self.workspace_root

        if not os.path.exists(root_dir):
            return ""

        tree_lines = []

        ignore_dirs = {
            "__pycache__",
            ".git",
            "venv",
            ".idea",
            "node_modules",
            "dist",
            ".next",
        }

        for root, dirs, files in os.walk(root_dir):
            dirs[:] = [d for d in dirs if d not in ignore_dirs]

            level = root.replace(root_dir, "").count(os.sep)
            indent = "│   " * level
            folder_name = os.path.basename(root)

            tree_lines.append(f"{indent}├── {folder_name}/")

            sub_indent = "│   " * (level + 1)

            for file in files:
                tree_lines.append(f"{sub_indent}├── {file}")

        return "\n".join(tree_lines)