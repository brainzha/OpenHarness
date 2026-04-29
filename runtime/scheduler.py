# =============================
# runtime/scheduler.py
# =============================

from .graph import ExecutionGraph
class DAGScheduler:
    """
    DAG Scheduler
    决定下一批可执行节点
    """

    def __init__(self, graph: ExecutionGraph):
        self.graph = graph

    def next_nodes(self):
        return self.graph.get_ready_nodes()
