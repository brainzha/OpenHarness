# =============================
# runtime/executor.py
# =============================

from .node import ExecNode
class NodeExecutor:
    """
    Node 执行器
    包装 ActionPlanner + Sandbox Executor
    """

    def __init__(self, action_planner, executor):
        self.action_planner = action_planner
        self.executor = executor

    def execute(self, node: ExecNode):
        node.status = "running"

        actions = self.action_planner.create_actions(node.step)
        results = []

        for action in actions:
            result = self._run_action(action)
            results.append(result)

        node.results = results
        node.status = "done"

        return results

    def _run_action(self, action: dict):
        action_type = action.get("type")

        if action_type == "bash":
            return self.executor.run(action["command"])

        elif action_type == "tool":
            return self.executor.call_tool(action)

        raise ValueError(f"Unknown action type: {action_type}")