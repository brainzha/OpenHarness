from typing import Optional
from agent.resume.agent_state import AgentState
from agent.resume import ResumeManager,CheckpointMode
from runtime.node import ExecNode
from runtime.graph import ExecutionGraph
from runtime.scheduler import DAGScheduler
from runtime.executor import NodeExecutor
from runtime.healer import GraphHealer


class ExecutionEngine:
    """
    Production-grade Runtime Engine
    """

    def __init__(
        self,
        planner,
        action_planner,
        executor,
        resume_manager: ResumeManager,
    ):
        self.planner = planner
        self.action_planner = action_planner
        self.executor = executor
        self.resume_manager = resume_manager

        self.node_executor = NodeExecutor(
            action_planner=action_planner,
            executor=executor,
        )

    def run(
        self,
        goal: str,
        state: Optional[AgentState] = None,
    ):
        state = state or AgentState(goal=goal)

        if state.plan:
            print("[Runtime] Using cached plan")
            plan = state.plan
        else:
            print("[Runtime] Creating new plan")
            plan = self.planner.create_plan(goal)
            state.plan = plan

        graph = ExecutionGraph().build_from_plan(plan)
        scheduler = DAGScheduler(graph)
        healer = GraphHealer()

        while not graph.is_complete():
            ready_nodes = scheduler.next_nodes()

            if not ready_nodes:
                print("[Runtime] No executable nodes left")
                break

            for node in ready_nodes:
                try:
                    print(f"[Runtime] Executing {node.id}")
                    self.node_executor.execute(node)

                    state.current_step = node.step_index + 1
                    self.resume_manager.save(
                        state,
                        mode=CheckpointMode.AUTO,
                    )

                except Exception as e:
                    healed = healer.try_heal(node, e)

                    if not healed:
                        state.last_error = str(e)
                        self.resume_manager.save(
                            state,
                            mode=CheckpointMode.ERROR,
                        )
                        raise

        print("[Runtime] Execution completed")
        return state