import subprocess
from tools.base import BaseTool


class GitTool(BaseTool):
    name = "git"

    def run(self, payload: dict):
        command = payload.get("command", "git status")

        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True
        )

        return result.stdout or result.stderr