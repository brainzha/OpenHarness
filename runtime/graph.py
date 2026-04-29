# =============================
# runtime/graph.py
# =============================

from typing import List, Dict
from .node import ExecNode

class ExecutionGraph:
    """
    Execution Graph
    当前默认 linear graph
    后续可升级为完整 DAG
    """

    def __init__(self):
        self.nodes: Dict[str, ExecNode] = {}

    def build_from_plan(self, plan: List[dict]):
        prev_node_id = None

        for idx, step in enumerate(plan):
            node_id = f"step_{idx}"
            deps = [prev_node_id] if prev_node_id else []

            node = ExecNode(
                id=node_id,
                step_index=idx,
                step=step,
                dependencies=deps,
            )

            self.nodes[node_id] = node
            prev_node_id = node_id

        return self

    def get_ready_nodes(self) -> List[ExecNode]:
        ready = []

        for node in self.nodes.values():
            if node.status != "pending":
                continue

            deps_done = all(
                self.nodes[dep].status == "done"
                for dep in node.dependencies
            )

            if deps_done:
                ready.append(node)

        return ready

    def is_complete(self) -> bool:
        return all(node.status == "done" for node in self.nodes.values())

