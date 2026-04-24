from tools.bash import BashTool

class ToolRegistry:
    """
    Tool 注册中心
    """
    def __init__(self):
        self.tools = {}

    def register(self, tool):
        self.tools[tool.name] = tool

    def register_default_tools(self):
        self.register(BashTool())

    def dispatch(self, tool_name: str, **kwargs):
        if tool_name not in self.tools:
            raise ValueError(f"Tool not found: {tool_name}")

        return self.tools[tool_name].run(**kwargs)