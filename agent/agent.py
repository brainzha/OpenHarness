import time
import uuid

# 从不同的模块中导入所需的类
from agent.planner import Planner
from agent.resume.agent_state import AgentState
from harness.policy import PolicyEngine
from agent.resume import ResumeManager, ResumeMode, StepResult

class HarnessAgent:
    def __init__(self, model, config, sandbox, memory):
        # 初始化时接收模型、配置、沙箱和记忆组件
        self.model = model
        self.config = config
        self.sandbox = sandbox
        self.memory = memory

        # 创建智能体的内部状态、规划器和策略引擎实例
        self.state = AgentState()
        self.planner = Planner(model)
        self.policy = PolicyEngine(config)
        self.resume_manager: ResumeManager = None

    def run(self, goal: str):
        # 1. 设置本次任务的目标
        self.state.goal = goal
        self.resume_manager = ResumeManager(goal=goal, auto_checkpoint=True)
        decision = self.resume_manager.initialize()
        print(f"Decision mode {decision.mode}")
        # 2. 根据决策分三条路
        if decision.mode == ResumeMode.FULL_RESUME:
            # 直接用历史 state，current_step 之前的步骤全部跳过
            self.state = decision.state
            print(f"[Agent] Resuming from step {self.state.current_step} / {len(self.state.full_plan)}")
        elif decision.mode == ResumeMode.PARTIAL_REPLAN:
            # 保留已完成的步骤，只对剩余部分重新规划
            self.state = decision.state
            remaining_goal = f"{goal} (继续从步骤 {decision.resume_from_step})"
            new_steps = self.planner.create_plan(remaining_goal)
            # 截断旧计划，拼接新规划的步骤
            self.state.full_plan = self.state.full_plan[:decision.resume_from_step] + new_steps
            self.state.current_step = decision.resume_from_step
            self.state.failed_steps.clear()
            print(f"[Agent] Partial replan: {len(new_steps)} new steps from step {decision.resume_from_step}")
        else:
            # HARD_RESET：全新开始
            self.state = AgentState(
                goal=goal,
                session_id=str(uuid.uuid4())[:8],
                created_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
            self.state.full_plan = self.planner.create_plan(goal)
            self.resume_manager.state = self.state  # 同步给 manager
            # 任务完成，更新记忆摘要，清理 checkpoint
            self.memory.set_goal(goal)
            self.memory.set_summary(self.state.context_summary)
            self.resume_manager.save()
            print(f"[Agent] Fresh start: {len(self.state.full_plan)} steps planned")
            
        print(f"full_plan {self.state.full_plan}")
        # 3. 遍历计划中的每一步，并执行
        for idx, step in enumerate(self.state.full_plan):
            if idx < self.state.current_step:
                continue  # resume 场景：跳过已完成的步骤

            action = {"type": "bash", "command": step}

            # 4. 策略检查
            if not self.policy.check(action, self.state):
                self.resume_manager.save()  # 保存现场再退出
                return f"Action blocked by policy: {action}"
            print(f"Policy check")
            # 5. 执行前记录快照基线
            snapshot = self.resume_manager.before_step(idx, {"action": action})
            print(f"Snapshot step {step} idx {idx}")
            
            # 6. 沙箱执行，捕获异常防止崩溃丢失进度
            try:
                result = self.sandbox.execute(action)
                snapshot.add_tool_output("bash", result)

                step_result = StepResult(
                    step_id=str(idx),
                    tool="bash",
                    status="success",
                    output=result,
                )
            except Exception as e:
                step_result = StepResult(
                    step_id=str(idx),
                    tool="bash",
                    status="failed",
                    error=str(e),
                )
            
            

        # 7. 任务完成后，将整个任务的“目标”和“历史”保存到记忆中
        self.memory.set_goal(goal)
        self.memory.set_summary(self.state.context_summary)
        # 8. 返回完整的执行历史
        return self.state.completed_steps