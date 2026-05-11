import os
from sandbox.runner import SandboxRunner
from sandbox.docker_runner import DockerSandbox
from sandbox.filesystem import FileSystemManager


class ActionExecutor:
    """
    Action 执行器
    """

    def __init__(self, use_docker=False):
        self.runner = SandboxRunner()
        self.docker = DockerSandbox()
        self.fs = FileSystemManager()
        self.use_docker = use_docker


    def execute_file(self, file_data: dict, cwd: str = "."):
        """
        执行单个文件写入

        file_data:
        {
            "path": "src/App.tsx",
            "content": "..."
        }
        """

        # -------------------------------------------------
        # 1. 参数解析
        # -------------------------------------------------

        path = file_data.get("path")
        content = file_data.get("content", "")

        print(
            f"[ActionExecutor] "
            f"path={path}\n"
        )

        # -------------------------------------------------
        # 2. 参数校验
        # -------------------------------------------------

        if not path:
            return {
                "success": False,
                "message": "missing file path",
            }

        if isinstance(path, tuple):
            path = path[0]

        if isinstance(cwd, tuple):
            cwd = cwd[0]

        # -------------------------------------------------
        # 3. 生成完整路径
        # -------------------------------------------------

        full_path = os.path.join(cwd, path)

        print(
            f"[ActionExecutor] "
            f"full_path={full_path}"
        )

        # -------------------------------------------------
        # 4. 创建父目录
        # -------------------------------------------------

        parent_dir = os.path.dirname(full_path)

        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        # -------------------------------------------------
        # 5. 写文件
        # -------------------------------------------------

        try:

            with open(
                full_path,
                "w",
                encoding="utf-8",
            ) as f:
                f.write(content)

            return {
                "success": True,
                "message": f"file written: {full_path}",
                "path": full_path,
            }

        except Exception as e:

            return {
                "success": False,
                "message": str(e),
                "path": full_path,
            }

    def execute_command(self, command: str,cwd:str):
        """
        执行 commands 中的 shell 命令
        """
        if self.use_docker:
            return self.docker.execute(command)

        return self.runner.execute(command,cwd)
