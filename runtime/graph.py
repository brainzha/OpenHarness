from typing import Dict, List

from runtime.node import ExecutionNode, NodeStatus


class ExecutionGraph:
    """
    Global Execution Graph

    所有 node 都在一个 graph 中。
    """

    def __init__(self):
        self.nodes: Dict[str, ExecutionNode] = {}

    # ============================================
    # BASIC GRAPH OPS
    # ============================================

    def add_node(self, node: ExecutionNode):
        self.nodes[node.id] = node

    def add_dependency(self, node_id: str, dependency_id: str):
        self.nodes[node_id].dependencies.append(dependency_id)

    def get_node(self, node_id: str):
        return self.nodes[node_id]

    # ============================================
    # READY NODES
    # ============================================

    def get_ready_nodes(self) -> List[ExecutionNode]:
        ready = []

        for node in self.nodes.values():

            if node.status != NodeStatus.PENDING:
                continue

            deps_done = all(
                self.nodes[dep].status == NodeStatus.COMPLETED
                for dep in node.dependencies
            )

            if deps_done:
                ready.append(node)

        return ready

    # ============================================
    # COMPLETE CHECK
    # ============================================

    def is_complete(self):
        return all(
            node.status == NodeStatus.COMPLETED
            for node in self.nodes.values()
        )

    # ============================================
    # SUBGRAPH INJECTION
    # ============================================

    def inject_subgraph(
        self,
        parent_node_id: str,
        subgraph: "ExecutionGraph",
    ):
        """
        动态插入 subgraph
        """

        parent = self.nodes[parent_node_id]

        for node in subgraph.nodes.values():
            self.add_node(node)

        parent.expanded = True
        
    
    def describe(self) -> str:
        lines = ["\n========== ExecutionGraph =========="]

        for node_id, node in self.nodes.items():
            lines.append(f"Node ID      : {node_id}")
            lines.append(f"Title        : {node.title}")
            lines.append(f"Step Index   : {node.step_index}")
            lines.append(f"Dependencies : {node.dependencies}")
            lines.append("------------------------------------")

        lines.append("====================================\n")

        return "\n".join(lines)    
    