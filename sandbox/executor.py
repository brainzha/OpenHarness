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

    def execute_file(self, file_data: dict):
        """
        执行 files 中的文件创建
        """
        return self.fs.write_file(
            path=file_data["path"],
            content=file_data["content"]
        )

    def execute_command(self, command: str,cwd:str):
        """
        执行 commands 中的 shell 命令
        """
        if self.use_docker:
            return self.docker.execute(command)

        return self.runner.execute(command,cwd)
