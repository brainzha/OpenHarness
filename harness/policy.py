class PolicyEngine:
    """
    策略引擎（生产级版本）

    功能：
    - 动作执行前安全校验
    - 支持危险命令拦截
    - 支持按动作类型校验（bash / file / network）
    - 支持从配置动态加载规则
    - 支持返回详细拒绝原因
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
    def __init__(self, config):
        self.rules = config.get("rules",{})
        self.forbidden_commands = self.rules.get(
            "forbidden_commands",
            self.DEFAULT_FORBIDDEN_COMMANDS,
        )

        self.allowed_action_types = self.rules.get(
            "allowed_action_types",
            ["bash", "file", "read", "write"],
        )
        
    
    def check(self, action: dict, state=None) -> tuple[bool, str]:
        """
        检查动作是否允许执行

        参数：
        - action: 动作对象
          示例：
          {
              "type": "bash",
              "command": "npm install"
          }

        返回：
        - (True, "")：允许执行
        - (False, "拒绝原因")：禁止执行
        """

        if not isinstance(action, dict):
            return False, "Action 必须是 dict 格式"

        action_type = action.get("type", "")

        if not self._check_action_type(action_type):
            return False, f"不允许的动作类型: {action_type}"

        if action_type == "bash":
            command = action.get("command", "")
            return self._check_command(command)

        return True, ""

    def _check_action_type(self, action_type: str) -> bool:
        """
        检查动作类型是否合法
        """
        return action_type in self.allowed_action_types

    def _check_command(self, command: str) -> tuple[bool, str]:
        """
        检查 shell 命令是否合法
        """

        if not command.strip():
            return False, "命令不能为空"

        lower_command = command.lower()

        for forbidden in self.forbidden_commands:
            if forbidden.lower() in lower_command:
                return False, f"检测到危险命令: {forbidden}"

        return True, ""

    def add_forbidden_command(self, command: str):
        """
        动态添加危险命令
        """
        if command not in self.forbidden_commands:
            self.forbidden_commands.append(command)

    def remove_forbidden_command(self, command: str):
        """
        动态移除危险命令
        """
        if command in self.forbidden_commands:
            self.forbidden_commands.remove(command)

    def show_rules(self) -> dict:
        """
        查看当前策略规则
        """
        return {
            "forbidden_commands": self.forbidden_commands,
            "allowed_action_types": self.allowed_action_types,
        }
        