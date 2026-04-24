import subprocess
from tools.base import BaseTool


class TestTool(BaseTool):
    name = "test"

    def run(self, payload: dict):
        command = payload.get("command", "pytest")

        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True
        )

        return result.stdout or result.stderr