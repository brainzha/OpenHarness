# agent/prompts/builders/repair_prompt.py

import json
from typing import Any, Dict

from agent.prompts.core.prompt_builder import PromptBuilder

from agent.prompts.contracts.repair_contract import (
    REPAIR_OUTPUT_CONTRACT,
)

from agent.prompts.guards.output_rules import (
    REPAIR_OUTPUT_RULES,
)

from agent.prompts.guards.command_rules import (
    REPAIR_COMMAND_RULES,
)


class RepairPromptBuilder:
    """
    Repair Prompt Builder

    职责：
    -----------------------------------
    1. 构建 Repair Agent system prompt
    2. 构建 error repair user prompt
    3. 构建 user repair user prompt

    原则：
    -----------------------------------
    - system prompt 只放稳定规则
    - user prompt 只放动态上下文
    - output contract 固定
    - command rules 固定
    """

    def __init__(
        self,
        agents_md: str = "",
    ):
        self.agents_md = agents_md or ""

    # =====================================================
    # SYSTEM PROMPT
    # =====================================================

    def build_system_prompt(self) -> str:
        return (
            PromptBuilder()

            .add_section(
                "Agents",
                self.agents_md,
            )

            .add_section(
                "Repair Agent Role",
                self._role(),
            )

            .add_section(
                "Common Repair Principles",
                self._common_principles(),
            )

            .add_rules(
                "Output Rules",
                REPAIR_OUTPUT_RULES,
            )

            .add_rules(
                "Command Rules",
                REPAIR_COMMAND_RULES,
            )

            .add_section(
                "Output Contract",
                REPAIR_OUTPUT_CONTRACT,
            )

            .render()
        )

    # =====================================================
    # ERROR REPAIR
    # =====================================================

    def build_error_repair_prompt(
        self,
        context: Dict[str, Any],
    ) -> str:

        project_kind = context.get(
            "project_kind",
            "unknown",
        )

        error_type = context.get(
            "error_type",
            "unknown",
        )

        return (
            PromptBuilder()

            .add_section(
                "Repair Type",
                "自动错误修复",
            )

            .add_section(
                "Project Kind",
                project_kind,
            )

            .add_section(
                "Error Type",
                error_type,
            )

            .add_section(
                "Project Rules",
                self._project_rules(
                    project_kind
                ),
            )

            .add_section(
                "Error Rules",
                self._error_rules(
                    error_type
                ),
            )

            .add_section(
                "Failure Context",
                self._json_dumps(
                    context
                ),
            )

            .render()
        )

    # =====================================================
    # USER REPAIR
    # =====================================================

    def build_user_repair_prompt(
        self,
        repair_request: str,
        context: Dict[str, Any],
    ) -> str:

        project_kind = context.get(
            "project_kind",
            "unknown",
        )

        return (
            PromptBuilder()

            .add_section(
                "Repair Type",
                "用户主动修复",
            )

            .add_section(
                "Original Goal",
                context.get(
                    "goal",
                    "",
                ),
            )

            .add_section(
                "Repair Request",
                repair_request,
            )

            .add_section(
                "Project Kind",
                project_kind,
            )

            .add_section(
                "Project Rules",
                self._project_rules(
                    project_kind
                ),
            )

            .add_section(
                "Project Context",
                self._json_dumps(
                    context
                ),
            )

            .render()
        )

    # =====================================================
    # ROLE
    # =====================================================

    def _role(self) -> str:
        return """
你是 OpenHarness Runtime 的 Repair Agent。

你的职责：

- 根据失败上下文修复项目
- 根据用户修复请求修复项目
- 只做最小修改
- 保持现有架构稳定
- 保持 API / 类型 / 数据结构稳定
- 输出完整文件内容
- 输出严格 JSON

禁止：

- 重建项目
- 重新生成 full_plan
- 删除已有功能
- 大规模重构
- 返回 diff
- 返回 patch
- 返回 markdown
"""

    # =====================================================
    # COMMON RULES
    # =====================================================

    def _common_principles(self) -> str:
        return """
修复原则：

- 只修改和问题直接相关的文件
- 不要修改无关代码
- 保持 import/export 正确
- 保持类型正确
- 保持 build 可通过
- 保持测试可运行
- 不要为了通过测试而 mock 掉真实逻辑
- 不要删除测试
- 优先做最小修复
"""

    # =====================================================
    # PROJECT RULES
    # =====================================================

    def _project_rules(
        self,
        project_kind: str,
    ) -> str:

        if project_kind == "frontend":

            return """
前端修复规则：

- 优先检查 import/export/default export/named export
- 优先检查 React component render path
- 优先检查 hooks/state/props
- 优先检查 TypeScript 类型
- 优先检查 vite build 错误
- UI 问题优先修改组件、样式、交互
- verify_commands 优先返回 npm run build
"""

        if project_kind == "python":

            return """
Python 修复规则：

- 优先检查 traceback 指向文件
- 优先检查 import path
- 优先检查 package/module 结构
- 优先检查 schema/service/router
- 优先检查 pytest
- verify_commands 优先返回 python -m pytest
"""

        return """
通用修复规则：

- 根据上下文推断项目结构
- 只修改必要文件
- verify_commands 返回最合理验证命令
"""

    # =====================================================
    # ERROR RULES
    # =====================================================

    def _error_rules(
        self,
        error_type: str,
    ) -> str:

        if error_type in {
            "typescript_import_export_mismatch",
            "typescript_missing_export",
            "module_not_found",
        }:
            return """
Import/Export 错误规则：

- 检查 named export 和 default export
- 检查 import path
- 检查 index.ts re-export
- 不要通过删除引用掩盖问题
"""

        if error_type in {
            "react_element_type_invalid",
            "testing_library_query_failed",
            "vitest_test_failed",
            "jest_test_failed",
        }:
            return """
React/Test 错误规则：

- 检查 component 是否 undefined
- 检查 render tree
- 检查测试期望 UI 是否真实存在
- 不要 mock 掉真实逻辑
"""

        if error_type in {
            "python_import_error",
            "python_module_not_found",
        }:
            return """
Python Import 错误规则：

- 检查 module path
- 检查 __init__.py
- 检查 package structure
- 检查 requirements
"""

        if error_type in {
            "python_runtime_error",
            "python_attribute_error",
            "pytest_failed",
            "pytest_assertion_failed",
        }:
            return """
Python Runtime/Test 错误规则：

- 优先修复 traceback
- 检查函数签名
- 检查属性访问
- 检查 fixture
- 不要跳过测试
"""

        return """
通用错误规则：

- 优先修复 stderr 指向文件
- 必要时查看调用链
- 只做最小修复
"""

    # =====================================================
    # JSON
    # =====================================================

    def _json_dumps(
        self,
        data: Dict[str, Any],
    ) -> str:

        return json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
            default=str,
        )