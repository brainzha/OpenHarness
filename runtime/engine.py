# ============================================
# runtime/engine.py
# ============================================
from dataclasses import dataclass
from typing import Any, Dict, Optional, List
from runtime.scheduler import DAGScheduler
from runtime.executor import NodeExecutor
from runtime.node import NodeStatus
from runtime.graph import ExecutionGraph
from agent.resume import NodeResult
from dataclasses import (
    dataclass,
    field,
    asdict,
)
from harness.policy import PolicyEngine
@dataclass
class ExecutionResult:
    success: bool
    status: str
    graph: Any
    completed_nodes: List[str]
    failed_node: Optional[str] = None
    error: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    def to_dict(self):
        data = asdict(self)
        return data


class ExecutionEngine:

    def __init__(
        self,
        sandbox,
        execute_agent,
        graph_compiler,
        resume_manager=None,
        policy_engine=None,
    ):
        self.resume_manager = resume_manager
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
    )->ExecutionResult:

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
                        f"[ExecutionEngine] execute "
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
                        f"[ExecutionEngine] completed "
                        f"{node.id}"
                    )

                    self._record_node_result(
                        node=node,
                        result=result,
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
                        f"[ExecutorEngine] failed "
                        f"node={node.id}"
                    )

                    # save failed state
                    if progress_callback:

                        progress_callback(
                            graph
                        )
                    failure = ExecutionResult(
                            success=False,
                            status="failed",
                            graph=graph,
                            completed_nodes=[
                                n.id for n in graph.nodes.values()
                                if n.status == NodeStatus.COMPLETED
                            ],
                            failed_node=node.id,
                            error=str(e),
                            result=node.result,
                        )
                    node.status = NodeStatus.FAILED
                    node.result = {"error": str(e)}

                    self._record_node_result(
                        node=node,
                        result=node.result,
                    )
                    return failure
                
        return  ExecutionResult(
            success=True,
            status="completed",
            graph=graph,
            completed_nodes=[
                node.id
                for node in graph.nodes.values()
                if node.status == NodeStatus.COMPLETED
            ],
        )
        
    def _record_node_result(
        self,
        node,
        result: Dict[str, Any],
    ) -> None:
        if not self.resume_manager or not self.resume_manager.state:
            return

        state = self.resume_manager.state

        if state.node_results is None:
            state.node_results = {}

        node_result = NodeResult(
            node_id=node.id,
            status=node.status,
            result=result,
            error=getattr(node, "error", None),
        )

        state.node_results[node.id] = node_result
        state.current_node = node.id

        state.node_runtime[node.id] = {
            "status": node.status.value
            if hasattr(node.status, "value")
            else str(node.status),
            "error": getattr(node, "error", None),
        }

        self.resume_manager.save()