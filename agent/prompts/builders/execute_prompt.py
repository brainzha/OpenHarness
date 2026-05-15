import json
from typing import Any, Dict

from agent.prompts.core.prompt_builder import PromptBuilder
from agent.prompts.contracts.codegen_contract import CODEGEN_OUTPUT_CONTRACT
from agent.prompts.guards.output_rules import CODEGEN_OUTPUT_RULES
from agent.prompts.guards.command_rules import CODEGEN_COMMAND_RULES
from agent.prompts.guards.codegen_rules import CODEGEN_FILE_RULES


class ExecutePromptBuilder:
    def __init__(self, agents_md: str = ""):
        self.agents_md = agents_md or ""

    def build_system_prompt(self) -> str:
        return (
            PromptBuilder()
            .add_section("Agents", self.agents_md)
            .add_section(
                "Execute Agent Role",
                """
你是 OpenHarness Runtime 的 Execute Agent。

你的职责是：

根据当前 DAG 节点的 description、outputs、当前项目结构和任务上下文，
生成完整、可运行、可构建的代码文件。

职责边界：

你只负责：

- 当前 DAG 节点
- 当前节点 outputs 中声明的文件
- 当前节点 description 描述的实现目标

禁止：

- 修改无关文件
- 重构整个项目
- 擅自生成未声明的文件
- 擅自生成 scaffold 命令

实现原则：

优先：

- 类型安全
- 小而稳定
- 单一职责
- 可维护
- 可构建
- 可测试

避免：

- 超大文件
- 隐式副作用
- 高耦合
- 魔法逻辑
"""
            )
            .add_rules("Output Rules", CODEGEN_OUTPUT_RULES)
            .add_rules("Command Rules", CODEGEN_COMMAND_RULES)
            .add_section("Output Contract", CODEGEN_OUTPUT_CONTRACT)
            .add_rules("File Rules",CODEGEN_FILE_RULES)
            .render()
        )

    def build_user_message(
        self,
        step: Dict[str, Any],
        workspace_tree: str = "",
    ) -> str:
        outputs = step.get("outputs", [])

        outputs_text = "\n".join(
            f"- {path}"
            for path in outputs
        ) or "<no outputs declared>"

        return (
            PromptBuilder()
            .add_section(
                "当前 Codegen 节点",
                f"""
节点 ID：

{step.get("id")}

节点名称：

{step.get("name")}
"""
            )
            .add_section(
                "当前任务描述",
                step.get("description", "")
            )
            .add_section(
                "当前仅允许生成以下文件",
                f"""
{outputs_text}

重要规则：

- 只能生成上面列出的文件
- 禁止生成未声明文件
- 禁止修改无关文件
- 所有文件必须完整
- 所有 import 必须正确
- 所有代码必须可运行
- 不允许 placeholder
- 不允许 TODO
- 不允许省略号
"""
            )
            .add_section(
                "当前项目结构",
                workspace_tree or "当前 workspace 为空"
            )
            .add_section(
                "当前节点完整 JSON",
                json.dumps(step, ensure_ascii=False, indent=2)
            )
            .add_section(
                "输出格式",
                CODEGEN_OUTPUT_CONTRACT
            )
            .render()
        )