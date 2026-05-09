# ============================================
# compiler/graph_compiler.py
# ============================================

from runtime.graph import ExecutionGraph
from runtime.node import ExecutionNode


class GraphCompiler:
    """
    full_plan -> Global DAG Graph
    """

    def compile(self, full_plan):

        graph = ExecutionGraph()
        for idx, step in enumerate(
            full_plan["data"]
        ):  
            node = ExecutionNode(
                id=str(step["id"]),
                
                step_index=idx,

                title=step.get(
                    "name",
                    f"step_{idx}"
                ),

                step=step,

                dependencies=step.get(
                    "depends_on",
                    []
                ),
            )

            graph.add_node(node)

        return graph