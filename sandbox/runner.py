import os
import subprocess
from typing import Optional, Dict, Any


class SandboxRunner:
    """
    Sandbox 命令执行器

    职责：
    - 执行 shell command
    - 支持 cwd
    - 支持 timeout
    - 对 npm / pip 等耗时命令做非交互优化

    返回统一 dict：
    {
        "success": bool,
        "returncode": int,
        "stdout": str,
        "stderr": str,
        "message": str,
    }
    """

    TIMEOUT_MAP = {
        "npm install": 300,
        "npm create": 300,
        "npm init": 300,
        "npx": 300,
        "pip install": 300,
        "npm run build": 180,
        "npm test": 180,
        "pytest": 180,
        "default": 180,
    }

    def __init__(
        self,
        cwd: Optional[str] = None,
        timeout: int = 180,
    ):
        self.default_cwd = cwd or os.getcwd()
        self.default_timeout = timeout

    def execute(
        self,
        command: str,
        cwd: Optional[str] = None,
    ) -> Dict[str, Any]:

        if not isinstance(command, str) or not command.strip():
            return self._error(
                message="Command must be non-empty string",
                returncode=1,
            )

        run_cwd = cwd or self.default_cwd
        timeout = self._get_timeout(command)
        optimized_command = self._optimize_command(command)

        print(f"[SandboxRunner] original : {command}")
        print(f"[SandboxRunner] optimized: {optimized_command}")
        print(f"[SandboxRunner] cwd      : {run_cwd}")
        print(f"[SandboxRunner] timeout  : {timeout}s")

        env = self._build_env()

        try:
            completed = subprocess.run(
                optimized_command,
                shell=True,
                cwd=run_cwd,
                timeout=timeout,
                capture_output=True,
                text=True,
                env=env,
            )

            stdout = (completed.stdout or "").strip()
            stderr = (completed.stderr or "").strip()
            returncode = completed.returncode

            success = returncode == 0

            return {
                "success": success,
                "returncode": returncode,
                "stdout": stdout,
                "stderr": stderr,
                "message": (
                    "command executed"
                    if success
                    else "command failed"
                ),
            }

        except subprocess.TimeoutExpired as exc:
            stdout = (
                (exc.stdout or "").strip()
                if isinstance(exc.stdout, str)
                else ""
            )

            return self._error(
                stdout=stdout,
                stderr=f"Command timeout after {timeout}s: {optimized_command}",
                returncode=124,
                message="command timeout",
            )

        except Exception as exc:
            return self._error(
                stderr=str(exc),
                returncode=1,
                message="command exception",
            )

    def _get_timeout(self, command: str) -> int:
        lower = command.lower()

        for key, timeout in self.TIMEOUT_MAP.items():
            if key != "default" and key in lower:
                return timeout

        return self.TIMEOUT_MAP.get(
            "default",
            self.default_timeout,
        )

    def _optimize_command(self, command: str) -> str:
        """
        保留 cd xxx && 结构，只增强 npm 命令本体。
        """

        command = command.strip()

        if (
            "npm create vite" in command
            or "npm init vite" in command
        ):
            if "--yes" not in command and "-y" not in command:
                command = f"{command} --yes"

            command = self._prefix_env(command)

        if "npm install" in command:
            command = command.replace(
                "npm install",
                (
                    "npm install "
                    "--prefer-offline "
                    "--no-audit "
                    "--no-fund "
                    "--progress=false"
                ),
                1,
            )

            command = self._prefix_env(command)

        return command

    def _prefix_env(self, command: str) -> str:
        prefix = (
            "CI=true "
            "npm_config_yes=true "
            "npm_config_fund=false "
            "npm_config_audit=false "
        )

        if command.startswith("CI=true"):
            return command

        if "&&" in command:
            left, right = command.split("&&", 1)
            return f"{left.strip()} && {prefix}{right.strip()}"

        return f"{prefix}{command}"

    def _build_env(self) -> dict:
        env = os.environ.copy()

        env["CI"] = "true"
        env["npm_config_yes"] = "true"
        env["npm_config_fund"] = "false"
        env["npm_config_audit"] = "false"
        env["npm_config_progress"] = "false"

        return env

    def _success(
        self,
        stdout: str = "",
        stderr: str = "",
        message: str = "success",
        returncode: int = 0,
    ) -> Dict[str, Any]:
        return {
            "success": True,
            "returncode": returncode,
            "stdout": stdout or "",
            "stderr": stderr or "",
            "message": message,
        }

    def _error(
        self,
        stdout: str = "",
        stderr: str = "",
        message: str = "error",
        returncode: int = 1,
    ) -> Dict[str, Any]:
        return {
            "success": False,
            "returncode": returncode,
            "stdout": stdout or "",
            "stderr": stderr or message or "",
            "message": message,
        }