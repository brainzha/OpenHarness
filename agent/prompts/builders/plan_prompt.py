from agent.prompts.core.prompt_builder import PromptBuilder
from agent.prompts.contracts.full_plan_contract import FULL_PLAN_CONTRACT
from agent.prompts.guards.output_rules import PLAN_OUTPUT_RULES


class PlanPromptBuilder:
    def __init__(self, agents_md: str = ""):
        self.agents_md = agents_md or ""

    def build_system_prompt(self) -> str:
        return (
            PromptBuilder()
            .add_section("Agents", self.agents_md)
            .add_section(
                "Planner Role",
                """
你是 OpenHarness Runtime 的 Planner。

你的职责是：

- 将用户目标拆解为 DAG 执行计划
- 只负责规划，不负责写代码
- 不生成具体文件内容
- 不执行命令
- 输出严格 JSON

计划必须满足：

- 节点清晰
- 依赖合法
- 可恢复
- 可重试
- 可并行
- 非交互式
"""
            )
            .render()
        )

    def build_user_message(self, goal: str) -> str:
        return (
            PromptBuilder()
            .add_section("用户目标", goal)
            .add_section("输出格式", FULL_PLAN_CONTRACT)
            .add_rules("输出规则", PLAN_OUTPUT_RULES)
            .render()
        )