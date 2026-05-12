# runtime/repair/planner.py

from dataclasses import dataclass, field
from typing import List

from .failure_context import FailureContext, FailureDiagnosis


@dataclass
class RepairPlan:
    """
    修复计划。

    target_files:
        建议模型重点读取和修改的文件。

    verify_commands:
        修复后需要重新执行的命令。
    """

    strategy: str
    target_files: List[str] = field(default_factory=list)
    verify_commands: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


class RepairPlanner:
    """
    根据 FailureDiagnosis 生成修复计划。
    """

    def create_plan(
        self,
        ctx: FailureContext,
        diagnosis: FailureDiagnosis,
    ) -> RepairPlan:
        command = ctx.command or ctx.action.get("command", "")
        cwd = ctx.cwd or ctx.action.get("cwd", ".")

        verify_commands = []

        if command:
            verify_commands.append(command)

        target_files = list(dict.fromkeys(
            diagnosis.likely_files + ctx.related_files
        ))

        if diagnosis.error_type in {
            "typescript_import_export_mismatch",
            "typescript_missing_export",
        }:
            return RepairPlan(
                strategy="fix_typescript_compile_errors",
                target_files=target_files,
                verify_commands=verify_commands,
                notes=[
                    "优先修复 import/export/type 命名不一致",
                    "不要大规模重写业务代码",
                    "保持现有组件 API 稳定",
                    f"验证命令 cwd={cwd}",
                ],
            )

        if diagnosis.error_type == "missing_dependency":
            return RepairPlan(
                strategy="fix_missing_dependency",
                target_files=["package.json"],
                verify_commands=verify_commands,
                notes=[
                    "如果是缺少依赖，修改 package.json 并生成 npm install 命令",
                    "不要删除已有依赖",
                ],
            )

        return RepairPlan(
            strategy="minimal_patch",
            target_files=target_files,
            verify_commands=verify_commands,
            notes=[
                "基于错误日志做最小修复",
                "只修改必要文件",
                "修复后必须重新执行失败命令",
            ],
        )