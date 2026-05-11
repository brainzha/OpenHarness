# ============================================
# runtime/engine.py
# ============================================

from runtime.scheduler import DAGScheduler
from runtime.executor import NodeExecutor
from runtime.node import NodeStatus

from harness.policy import PolicyEngine


class ExecutionEngine:

    def __init__(
        self,
        sandbox,
        execute_agent,
        graph_compiler,
        resume_manager=None,
        policy_engine=None,
    ):

        self.graph_compiler = (
            graph_compiler
        )

        self.executor = NodeExecutor(
            sandbox=sandbox,
            resume_manager=resume_manager,
            execute_agent=execute_agent,
        )

        self.policy_engine = (
            policy_engine
            or PolicyEngine({})
        )

    # ==================================================
    # PUBLIC ENTRY
    # ==================================================

    def execute_plan(
        self,
        graph,
        progress_callback=None,
        context=None,
    ):

        context = context or {}
        print(f"[ExecutionEngine] {graph.describe()}")
        
        scheduler = DAGScheduler(graph)

        # ----------------------------------------------
        # DAG LOOP
        # ----------------------------------------------

        while not graph.is_complete():

            ready_nodes = (
                scheduler.next_nodes()
            )

            if not ready_nodes:

                pending = [
                    node.id
                    for node in graph.nodes.values()
                    if node.status
                    == NodeStatus.PENDING
                ]

                raise Exception(
                    "graph deadlock detected\n"
                    f"pending_nodes={pending}"
                )

            # ------------------------------------------
            # EXECUTE READY NODES
            # ------------------------------------------
            print(f"[ExecutionEngine] ready_nodes {ready_nodes}")
            for node in ready_nodes:

                if node.status in (
                    NodeStatus.COMPLETED,
                    NodeStatus.RUNNING,
                ):
                    continue

                try:

                    print(
                        f"\n"
                        f"[Runtime] execute "
                        f"node={node.id}\n"
                    )

                    # ==================================
                    # POLICY CHECK
                    # ==================================

                    allowed, reason = (
                        self.policy_engine.check(
                            action=node.step,
                            state=context,
                        )
                    )
                    print(f"allowed {allowed} reason {reason}")
                    if not allowed:

                        node.status = (
                            NodeStatus.BLOCKED
                        )

                        node.error = reason

                        node.result = {
                            "blocked": True,
                            "reason": reason,
                        }

                        print(
                            f"[Policy] blocked "
                            f"{node.id}"
                            f"{reason}"
                        )

                        if progress_callback:
                            progress_callback(
                                graph
                            )

                        continue

                    # ==================================
                    # EXECUTION
                    # ==================================

                    node.status = (
                        NodeStatus.RUNNING
                    )

                    result = (
                        self.executor.execute(
                            node
                        )
                    )

                    node.result = result
                    if not result.get("success", False):
                        node.status = NodeStatus.FAILED
                        node.error = result.get("error", "execution failed")
                        raise Exception(node.error)
                    
                    node.status = (
                        NodeStatus.COMPLETED
                    )

                    print(
                        f"[Runtime] completed "
                        f"{node.id}"
                    )

                    # ==================================
                    # SAVE PROGRESS
                    # ==================================

                    if progress_callback:

                        progress_callback(
                            graph
                        )

                except Exception as e:

                    node.status = (
                        NodeStatus.FAILED
                    )

                    node.error = str(e)

                    node.result = {
                        "error": str(e)
                    }

                    print(
                        f"[Runtime] failed "
                        f"node={node.id}"
                    )

                    # save failed state
                    if progress_callback:

                        progress_callback(
                            graph
                        )

                    raise Exception(
                        f"node execution failed\n"
                        f"node={node.id}\n"
                        f"error={e}"
                    )

        return graph