import subprocess


class SandboxRunner:
    def execute(self, action):
        if action["type"] != "bash":
            return "Unsupported action"

        try:
            result = subprocess.run(
                action["command"],
                shell=True,
                capture_output=True,
                text=True,
                timeout=10
            )
            return result.stdout or result.stderr
        except Exception as e:
            return str(e)