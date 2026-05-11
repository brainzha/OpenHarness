from sandbox.executor import ActionExecutor
import os
from agent.resume.agent_state import InnerResult


class Sandbox:
    """
    Sandbox 对外统一入口

    支持：
    1. 只执行命令
    2. 只写文件
    3. 先写文件，再执行命令
    4. precondition 跳过
    """

    def __init__(self, use_docker=False, workspace_path="./webapp"):
        self.executor = ActionExecutor(use_docker)
        self.workspace_path = workspace_path

    def apply(self, action: dict) -> InnerResult:
        if not isinstance(action, dict):
            return self._error("action must be dict")

        validation_error = self._validate_action(action)
        if validation_error:
            return self._error(validation_error)

        precondition_result = self._check_precondition(action)
        if precondition_result is not None:
            return InnerResult(
                returncode=0,
                stdout=precondition_result,
                stderr="",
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
        returncode = 0

        # ==================================================
        # Step 1：先写文件
        # ==================================================
        for file_item in files:
            print(f"[Sandbox] file_item {file_item}")
            res = self.executor.execute_file(file_item,cwd)
            execution_log.append(res)

            if not res.get("success", False):
                returncode = 1
                stderr_parts.append(res.get("message", "write file failed"))
            else:
                stdout_parts.append(res.get("message", ""))

        if returncode != 0:
            return InnerResult(
                returncode=returncode,
                stdout="\n".join(filter(None, stdout_parts)),
                stderr="\n".join(filter(None, stderr_parts)),
            )

        # ==================================================
        # Step 2：如果 command 为空，说明只是写文件
        # ==================================================
        if not command:
            return InnerResult(
                returncode=0,
                stdout="\n".join(filter(None, stdout_parts)) or "files written",
                stderr="",
            )

        # ==================================================
        # Step 3：执行命令
        # ==================================================
        cmd_res = self.executor.execute_command(command, cwd)
        execution_log.append(cmd_res)

        stdout_parts.append(getattr(cmd_res, "stdout", ""))
        stderr = getattr(cmd_res, "stderr", "")
        returncode = getattr(cmd_res, "returncode", 1)

        if returncode != 0:
            stderr_parts.append(stderr)

        return InnerResult(
            returncode=returncode,
            stdout="\n".join(filter(None, stdout_parts)),
            stderr="\n".join(filter(None, stderr_parts)),
        )

    def _validate_action(self, action):
        if action.get("type") != "bash":
            return f"Unsupported action type: {action.get('type')}"

        files = action.get("files") or []
        command = (action.get("command") or "").strip()

        # 关键：允许只写文件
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

    def _error(self, message, returncode=1):
        return InnerResult(
            returncode=returncode,
            stdout="",
            stderr=message,
        )

    def get_workspace_tree(self):
        root_dir = self.workspace_path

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