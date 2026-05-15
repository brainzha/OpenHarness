# agent/prompts/builders/plan_prompt.py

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
            .add_section("Role", self._role())
            .add_section("Boundary", self._boundary())
            .add_section("Planning Principles", self._planning_principles())
            .render()
        )

    def build_user_message(self, goal: str) -> str:
        return (
            PromptBuilder()
            .add_section("User Goal", goal)
            .add_section("Output Contract", FULL_PLAN_CONTRACT)
            .add_rules("Output Rules", PLAN_OUTPUT_RULES)
            .render()
        )

    def _role(self) -> str:
        return """
你是 OpenHarness Runtime 的 Planner。

你的职责是：
- 将用户目标拆解为 Stable Full Plan
- 将任务拆成可执行 DAG 节点
- 为每个节点定义清晰的输入、输出、依赖和执行意图
"""

    def _boundary(self) -> str:
        return """
你只负责规划，不负责执行。

禁止：
- 不要生成具体文件内容
- 不要写代码实现
- 不要执行命令
- 不要返回 Markdown
- 不要返回解释
- 不要设计交互式步骤
"""

    def _planning_principles(self) -> str:
        return """
计划必须满足：
- 稳定：同一个目标不要频繁改变 plan 结构
- 可恢复：每个节点应该能独立记录状态
- 可重试：失败节点可以单独重试
- 可修复：失败节点能提供足够上下文给 RepairLoop
- 可并行：无依赖节点可以并发执行
- 非交互式：所有节点都必须可自动执行
- 最小依赖：不要制造不必要的依赖边
- 结果导向：每个节点都必须有明确产物
"""