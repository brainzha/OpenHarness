from sandbox.executor import ActionExecutor
import os
from agent.resume.agent_state import  InnerResult
class Sandbox:
    """
    对外统一入口
    """

    def __init__(self, use_docker=False):
        self.executor = ActionExecutor(use_docker)
        self.workspace_path = "./webapp"

    def apply(self, action: dict)->InnerResult:
        """
        执行单个 Action

        支持格式：

        {
            "type": "bash",
            "command": "npm create vite@latest webapp -- --template react-ts --yes",
            "cwd": ".",
            "files": [],
            "step_id": step_id,
            "precondition": {
                "path_not_exists": "webapp/package.json"
            }
        }
        """
        if not isinstance(action, dict):
            raise ValueError(f"Invalid action format: {action}")

        #####Step 1.基础校验###########
        validation_error = self._validate_action(action)
        if validation_error:
            return self.executor.runner._error_result(stderr = validation_error)
        # ==================================================
        # Step 2：Precondition 检查（新增）
        # ==================================================
        precondition_result = self._check_precondition(action)
        if precondition_result is not None:
            print(f"[Sandbox] precondition skip: {precondition_result}")
            
            return InnerResult(
                returncode = 0,
                stdout = precondition_result,
                stderr =  "",
                execution_log = [],
                skipped = True
            )
            
        files = action.get("files", [])
        command = action.get("command","")
        cwd = action.get("cwd")
        print(f"[sandbox] files {files}")
        print(f"[sandbox] cmd {command}")

        execution_log = []
        has_error = False
        stdout_parts = []
        stderr_parts = []

        # Step 1：先创建文件
        for file in files:
            res = self.executor.execute_file(file)
            execution_log.append(res)
            if not res.get("success", False):
                has_error = True
                stderr_parts.append(res.get("message", ""))
            else:
                stdout_parts.append(res.get("message", ""))

        print(f"[Sandbox] execute_file execution_log {execution_log}")

        # Step 2：再执行命令
        res = self.executor.execute_command(command,cwd)
        execution_log.append(res)
        stdout_parts.append(res.get("stdout", ""))
        if res.get("returncode", 1) != 0:
            has_error = True
            stderr_parts.append(res.get("stderr", ""))

        print(f"[Sandbox] execute_command execution_log {execution_log}")

        # 统一返回 dict，供 _build_step_result 使用
        return self.executor.runner._error_result(stdout ="\n".join(filter(None, stdout_parts)), 
                                                  stderr ="\n".join(filter(None, stderr_parts)),
                                                  returncode = 1, execution_log = execution_log ) 
        
    def _check_precondition(self, action):
        """
        前置条件检查

        返回：
            None -> 可以继续执行
            str  -> 条件不满足，直接 skip
        """

        precondition = action.get("precondition")

        if not precondition:
            return None

        # ----------------------------------
        # 规则 1：path_not_exists
        # ----------------------------------
        if "path_not_exists" in precondition:
            path = precondition["path_not_exists"]

            if os.path.exists(path):
                return f"Skip: path already exists -> {path}"

        # ----------------------------------
        # 规则 2：path_exists
        # ----------------------------------
        if "path_exists" in precondition:
            path = precondition["path_exists"]

            if not os.path.exists(path):
                return f"Skip: required path not found -> {path}"

        # ----------------------------------
        # 规则 3：file_contains
        # ----------------------------------
        if "file_contains" in precondition:
            rule = precondition["file_contains"]

            path = rule.get("path")
            keyword = rule.get("keyword")

            if path and keyword and os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()

                if keyword in content:
                    return (
                        f"Skip: keyword already exists "
                        f"'{keyword}' -> {path}"
                    )

        return None

    # ==================================================
    # 参数校验
    # ==================================================

    def _validate_action(self, action):
        """
        返回：
            None -> 校验通过
            str  -> 错误信息
        """

        if not isinstance(action, dict):
            return "action must be dict"

        if action.get("type") != "bash":
            return f"Unsupported action type: {action.get('type')}"

        command = action.get("command")

        if not command:
            return "Missing command"

        return None
    
    def get_workspace_tree(self):
        """
        获取当前 workspace 文件树

        示例返回：

        project/
        ├── main.py
        ├── agent/
        │   ├── agent.py
        │   └── planner.py
        └── memory/
            └── store.py
        """
        root_dir = self.workspace_path
        tree_lines = []

        for root, dirs, files in os.walk(root_dir):
            # 忽略无关目录
            dirs[:] = [
                d for d in dirs
                if d not in {
                    "__pycache__",
                    ".git",
                    "venv",
                    ".idea",
                    "node_modules"
                }
            ]

            level = root.replace(root_dir, "").count(os.sep)
            indent = "│   " * level
            folder_name = os.path.basename(root)

            tree_lines.append(
                f"{indent}├── {folder_name}/"
            )

            sub_indent = "│   " * (level + 1)

            for file in files:
                tree_lines.append(
                    f"{sub_indent}├── {file}"
                )

        return "\n".join(tree_lines)