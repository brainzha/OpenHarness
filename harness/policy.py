from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class PolicyDecision:
    allowed: bool
    reason: str = ""


class PolicyEngine:
    """
    Policy Engine

    新版语义：
    - type     = 业务语义，例如 project_init / code_generation
    - executor = 执行方式，例如 shell / codegen / test / noop

    Policy 主要检查 executor + command。
    """

    DEFAULT_FORBIDDEN_COMMANDS = [
        "rm -rf",
        "shutdown",
        "reboot",
        "mkfs",
        "dd if=",
        "chmod 777 /",
        "curl | sh",
        "wget | sh",
        ":(){ :|:& };:",
    ]

    DEFAULT_ALLOWED_EXECUTORS = [
        "shell",
        "codegen",
        "test",
        "noop",
    ]

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        config = config or {}

        self.rules = config.get("rules", config)

        self.forbidden_commands = self.rules.get(
            "forbidden_commands",
            self.DEFAULT_FORBIDDEN_COMMANDS,
        )

        self.allowed_executors = self.rules.get(
            "allowed_executors",
            self.DEFAULT_ALLOWED_EXECUTORS,
        )

    def check(
        self,
        action: Dict[str, Any],
        state=None,
    ) -> Tuple[bool, str]:
        """
        兼容旧调用方式，返回 tuple。
        """

        decision = self.check_action(action, state)

        return decision.allowed, decision.reason

    def check_action(
        self,
        action: Dict[str, Any],
        state=None,
    ) -> PolicyDecision:

        if not isinstance(action, dict):
            return PolicyDecision(
                False,
                "Action must be dict",
            )

        executor = action.get("executor")

        # 兼容旧 schema
        if not executor:
            old_type = action.get("type", "")
            executor = old_type

        if not executor:
            return PolicyDecision(
                False,
                "Missing executor",
            )

        if executor not in self.allowed_executors:
            return PolicyDecision(
                False,
                f"Executor not allowed: {executor}",
            )

        if executor in ("shell", "test"):
            return self._check_shell_commands(
                action.get("command", [])
            )

        return PolicyDecision(True, "")

    def _check_shell_commands(
        self,
        commands,
    ) -> PolicyDecision:

        if isinstance(commands, str):
            commands = [commands]

        if not isinstance(commands, list):
            return PolicyDecision(
                False,
                "command must be string or list",
            )

        if not commands:
            return PolicyDecision(
                False,
                "shell command cannot be empty",
            )

        for command in commands:
            decision = self._check_command(command)

            if not decision.allowed:
                return decision

        return PolicyDecision(True, "")

    def _check_command(
        self,
        command: str,
    ) -> PolicyDecision:

        if not isinstance(command, str):
            return PolicyDecision(
                False,
                "command must be string",
            )

        if not command.strip():
            return PolicyDecision(
                False,
                "command cannot be empty",
            )

        lower_command = command.lower()

        for forbidden in self.forbidden_commands:
            if forbidden.lower() in lower_command:
                return PolicyDecision(
                    False,
                    f"Forbidden command detected: {forbidden}",
                )

        return PolicyDecision(True, "")

    def add_forbidden_command(self, command: str):
        if command not in self.forbidden_commands:
            self.forbidden_commands.append(command)

    def remove_forbidden_command(self, command: str):
        if command in self.forbidden_commands:
            self.forbidden_commands.remove(command)

    def show_rules(self) -> Dict[str, Any]:
        return {
            "forbidden_commands": self.forbidden_commands,
            "allowed_executors": self.allowed_executors,
        }