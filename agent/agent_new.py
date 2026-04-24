import time
import uuid

from agent.planner import Planner
from agent.state import AgentState
from harness.policy import PolicyEngine

# 导入 resume 模块
from resume import ResumeManager, ResumeMode, StepResult


class HarnessAgent:
    def __init__(self, model, config, sandbox, memory):
        self.model = model
        self.config = config
        self.sandbox = sandbox
        self.memory = memory

        self.planner = Planner(model)
        self.policy = PolicyEngine(config)

        # state 和 resume_manager 在 run() 里按需初始化
        self.state: AgentState = None
        self.resume_manager: ResumeManager = None

    def run(self, goal: str):
        # ── 1. 初始化 ResumeManager，决定走哪条启动路径 ──────────────
        self.resume_manager = ResumeManager(goal=goal, auto_checkpoint=True)
        decision = self.resume_manager.initialize()

        # ── 2. 根据决策分三条路 ──────────────────────────────────────
        if decision.mode == ResumeMode.FULL_RESUME:
            # 直接用历史 state，current_step 之前的步骤全部跳过
            self.state = decision.state
            print(f"[Agent] Resuming from step {self.state.current_step} / {len(self.state.full_plan)}")

        elif decision.mode == ResumeMode.PARTIAL_REPLAN:
            # 保留已完成的步骤，只对剩余部分重新规划
            self.state = decision.state
            remaining_goal = f"{goal} (continue from step {decision.resume_from_step})"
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
            print(f"[Agent] Fresh start: {len(self.state.full_plan)} steps planned")

        # ── 3. 从 current_step 开始执行，已完成的步骤自动跳过 ────────
        for idx, step in enumerate(self.state.full_plan):
            if idx < self.state.current_step:
                continue  # resume 场景：跳过已完成的步骤

            action = {"type": "bash", "command": step}

            # 4. 策略检查
            if not self.policy.check(action, self.state):
                self.resume_manager.save()  # 保存现场再退出
                return f"Action blocked by policy: {action}"

            # 5. 执行前记录快照基线
            snapshot = self.resume_manager.before_step(idx, {"action": action})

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

            # 7. 通知 manager 更新状态 + 自动保存 checkpoint
            if step_result.status == "success":
                self.resume_manager.after_step(step_result, snapshot=snapshot)
            else:
                # 失败时询问 manager 该怎么办
                action_advice = self.resume_manager.on_tool_failure(step_result)

                if action_advice == "retry":
                    # 重新执行当前步骤（简单起见退出循环让上层重试）
                    print(f"[Agent] Step {idx} failed, will retry on next run.")
                    return f"Step {idx} failed, resume to retry: {step_result.error}"

                elif action_advice == "skip":
                    print(f"[Agent] Step {idx} skipped.")
                    continue

                else:  # abort
                    print(f"[Agent] Step {idx} aborted after max retries.")
                    return f"Aborted at step {idx}: {step_result.error}"

        # ── 8. 全部步骤完成，保存记忆并清理 checkpoint ───────────────
        self.memory.save({
            "goal": goal,
            "history": [s.output for s in self.state.completed_steps],
        })

        self.resume_manager.clear()  # 任务完成，删除 checkpoint 防止下次误 resume
        print(f"[Agent] Done. {self.resume_manager.progress_summary()}")

        return [s.output for s in self.state.completed_steps]