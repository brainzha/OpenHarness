# runtime/repair/verifier.py

from typing import Any, Dict, List, Optional


class RepairVerifier:
    """
    修复验证器。

    职责：
    1. 重新执行原失败命令
    2. 返回统一 dict 结果
    3. 支持单命令 run_command()
    4. 兼容多命令 verify()
    """

    def __init__(self, sandbox):
        self.sandbox = sandbox

    def run_command(
        self,
        command: str,
        cwd: str = ".",
    ) -> Dict[str, Any]:
        command = (command or "").strip()

        if not command:
            return {
                "success": True,
                "returncode": 0,
                "command": command,
                "cwd": cwd,
                "stdout": "",
                "stderr": "",
                "message": "empty command skipped",
            }

        result = self._sandbox_apply(
            {
                "type": "bash",
                "command": command,
                "cwd": cwd,
                "files": [],
            }
        )

        return {
            "success": result.get("returncode", 1) == 0,
            "returncode": result.get("returncode", 1),
            "command": command,
            "cwd": cwd,
            "stdout": result.get("stdout", ""),
            "stderr": result.get("stderr", ""),
            "message": (
                "command verified"
                if result.get("returncode", 1) == 0
                else "command verify failed"
            ),
            "raw": result,
        }

    def verify(
        self,
        commands: List[str],
        cwd: str = ".",
    ) -> Dict[str, Any]:
        if not commands:
            return {
                "success": True,
                "returncode": 0,
                "cwd": cwd,
                "stdout": "",
                "stderr": "",
                "message": "no verify command",
                "results": [],
            }

        results = []
        stdout_parts = []
        stderr_parts = []

        for command in commands:
            result = self.run_command(
                command=command,
                cwd=cwd,
            )

            results.append(result)

            if result.get("stdout"):
                stdout_parts.append(result["stdout"])

            if result.get("stderr"):
                stderr_parts.append(result["stderr"])

            if not result.get("success"):
                return {
                    "success": False,
                    "returncode": result.get("returncode", 1),
                    "command": command,
                    "cwd": cwd,
                    "stdout": "\n".join(stdout_parts),
                    "stderr": "\n".join(stderr_parts),
                    "message": "verify failed",
                    "results": results,
                    "failed_result": result,
                }

        return {
            "success": True,
            "returncode": 0,
            "cwd": cwd,
            "stdout": "\n".join(stdout_parts),
            "stderr": "\n".join(stderr_parts),
            "message": "repair verified",
            "results": results,
        }

    def _sandbox_apply(self, action: Dict[str, Any]) -> Dict[str, Any]:
        res = self.sandbox.apply(action)
        return self._to_dict(res)

    def _to_dict(self, res) -> Dict[str, Any]:
        if hasattr(res, "to_dict"):
            return res.to_dict()

        if isinstance(res, dict):
            return res

        return {
            "returncode": getattr(res, "returncode", 1),
            "stdout": getattr(res, "stdout", ""),
            "stderr": getattr(res, "stderr", ""),
        }