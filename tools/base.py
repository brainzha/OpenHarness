class BaseTool:
    """
    所有 Tool 的基类
    """

    name = "base"

    def run(self, **kwargs):
        raise NotImplementedError