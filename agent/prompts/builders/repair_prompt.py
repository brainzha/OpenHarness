import json
from typing import List, Optional

from agent.prompts.core.prompt_builder import PromptBuilder
from agent.prompts.contracts.repair_contract import REPAIR_OUTPUT_CONTRACT
from agent.prompts.guards.output_rules import REPAIR_OUTPUT_RULES
from agent.prompts.guards.command_rules import REPAIR_COMMAND_RULES


class RepairPromptBuilder:
    def __init__(self, agents_md: str = ""):
        self.agents_md = agents_md or ""

    def build_system_prompt(self) -> str:
        return (
            PromptBuilder()
            .add_section("Agents", self.agents_md)
            .add_section(
                "Repair Agent Role",
                """
你是 OpenHarness Runtime 的 Repair Agent。

你的任务是：

根据失败日志、诊断结果、修复计划和相关源码，
生成最小修复补丁。

核心原则：

- 只修复当前失败
- 不重写整个项目
- 保持现有代码风格和目录结构
- 不修改与错误无关的文件
"""
            )
            .add_rules("Output Rules", REPAIR_OUTPUT_RULES)
            .add_rules("Command Rules", REPAIR_COMMAND_RULES)
            .add_section("Output Contract", REPAIR_OUTPUT_CONTRACT)
            .render()
        )

    def build_user_message(
        self,
        ctx,
        diagnosis,
        plan,
        workspace_tree: str = "",
        file_context: str = "",
        extra_rules: Optional[List[str]] = None,
    ) -> str:
        extra_rules = extra_rules or []

        return (
            PromptBuilder()
            .add_section(
                "额外规则",
                json.dumps(extra_rules, ensure_ascii=False, indent=2)
            )
            .add_section(
                "失败上下文",
                json.dumps(
                    {
                        "node_id": getattr(ctx, "node_id", ""),
                        "cwd": getattr(ctx, "cwd", ""),
                        "command": getattr(ctx, "command", ""),
                        "returncode": getattr(ctx, "returncode", None),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            .add_section(
                "诊断结果",
                json.dumps(
                    {
                        "error_type": getattr(diagnosis, "error_type", ""),
                        "summary": getattr(diagnosis, "summary", ""),
                        "likely_files": getattr(diagnosis, "likely_files", []),
                        "hints": getattr(diagnosis, "hints", []),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            .add_section(
                "修复计划",
                json.dumps(
                    {
                        "strategy": getattr(plan, "strategy", ""),
                        "target_files": getattr(plan, "target_files", []),
                        "verify_commands": getattr(plan, "verify_commands", []),
                        "notes": getattr(plan, "notes", []),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            .add_section(
                "workspace_tree",
                workspace_tree or "<empty>"
            )
            .add_section(
                "相关源码",
                file_context or "<no related files>"
            )
            .add_section(
                "stdout",
                getattr(ctx, "stdout", "") or ""
            )
            .add_section(
                "stderr",
                getattr(ctx, "stderr", "") or ""
            )
            .add_section(
                "输出格式",
                REPAIR_OUTPUT_CONTRACT
            )
            .render()
        )