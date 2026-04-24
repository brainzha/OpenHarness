import subprocess
from tools.base import BaseTool

class BashTool(BaseTool):
    name = "bash"

    def run(self, command: str):
        """
        执行 shell 命令
        """
        try:
            result = subprocess.check_output(
                command,
                shell=True,
                stderr=subprocess.STDOUT,
                text=True
            )
            return result.strip()
        except subprocess.CalledProcessError as e:
            return f"ERROR: {e.output}"