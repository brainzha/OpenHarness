# runtime/repair/planner.py

from dataclasses import dataclass, field
from typing import Any, Dict, List

from .failure_context import FailureContext, FailureDiagnosis


@dataclass
class RepairPlan:
    strategy: str
    project_kind: str = "unknown"
    error_type: str = "unknown"

    seed_files: List[str] = field(default_factory=list)
    target_files: List[str] = field(default_factory=list)

    include_import_graph: bool = True
    include_tests: bool = False
    include_nearby_files: bool = True
    include_config_files: bool = False
    include_dependency_files: bool = False
    include_runtime_entrypoints: bool = False

    # frontend only
    include_component_tree: bool = False

    max_depth: int = 1
    max_files: int = 20

    verify_commands: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


class RepairPlanner:
    """
    简化版 RepairPlanner。

    当前只区分：
    - frontend
    - python
    - unknown

    不读文件系统，只根据 FailureContext / FailureDiagnosis 做修复计划。
    """

    def create_plan(
        self,
        ctx: FailureContext,
        diagnosis: FailureDiagnosis,
    ) -> RepairPlan:
        command = ctx.command or ctx.action.get("command", "")
        cwd = ctx.cwd or ctx.action.get("cwd", ".")

        error_type = diagnosis.error_type or "unknown"
        project_kind = self._detect_project_kind(ctx, diagnosis, command)

        seed_files = self._unique(
            list(diagnosis.likely_files or [])
            + list(ctx.related_files or [])
        )

        verify_commands = [command] if command else []

        plan = RepairPlan(
            strategy="minimal_patch",
            project_kind=project_kind,
            error_type=error_type,
            seed_files=seed_files,
            target_files=list(seed_files),
            verify_commands=verify_commands,
            notes=[
                f"项目类型: {project_kind}",
                f"错误类型: {error_type}",
                f"验证命令 cwd={cwd}",
            ],
            metadata={"cwd": cwd},
        )

        # =====================================================
        # 1. 前端：import/export/module 问题
        # =====================================================

        if error_type in {
            "typescript_import_export_mismatch",
            "typescript_missing_export",
            "module_not_found",
        }:
            plan.strategy = "fix_frontend_import_or_module"
            plan.include_import_graph = True
            plan.include_nearby_files = True
            plan.include_config_files = True
            plan.include_dependency_files = error_type == "module_not_found"
            plan.max_depth = 2
            plan.max_files = 30
            plan.notes.extend([
                "优先修复 import/export/type 命名不一致",
                "检查 named import 与 default export 是否混用",
                "检查 import 路径是否正确",
                "不要大规模重写业务代码",
            ])
            return plan

        # =====================================================
        # 2. 前端：React / UI / 测试问题
        # =====================================================

        if error_type in {
            "react_element_type_invalid",
            "testing_library_query_failed",
            "vitest_test_failed",
            "jest_test_failed",
        }:
            plan.strategy = "fix_frontend_component_or_test"
            plan.project_kind = "frontend"
            plan.include_import_graph = True
            plan.include_tests = True
            plan.include_nearby_files = True
            plan.include_component_tree = True
            plan.include_config_files = True
            plan.max_depth = 3
            plan.max_files = 40
            plan.notes.extend([
                "优先判断是组件源码问题还是测试前置条件问题",
                "读取失败测试、被测组件及其 import graph",
                "检查组件是否进入真实渲染路径",
                "不要为了通过测试而 mock 掉真实逻辑",
            ])
            return plan

        # =====================================================
        # 3. Python：import / module 问题
        # =====================================================

        if error_type in {
            "python_import_error",
            "python_module_not_found",
        }:
            plan.strategy = "fix_python_import_or_module"
            plan.project_kind = "python"
            plan.include_import_graph = True
            plan.include_nearby_files = True
            plan.include_config_files = True
            plan.include_dependency_files = True
            plan.include_runtime_entrypoints = True
            plan.max_depth = 2
            plan.max_files = 30
            plan.notes.extend([
                "优先修复 Python import 路径或模块缺失问题",
                "检查包目录是否缺少 __init__.py",
                "检查 pyproject.toml / requirements.txt 是否缺少依赖",
                "不要删除已有依赖",
            ])
            return plan

        # =====================================================
        # 4. Python：运行时 / 测试问题
        # =====================================================

        if error_type in {
            "python_runtime_error",
            "python_attribute_error",
            "pytest_assertion_failed",
            "pytest_failed",
        }:
            plan.strategy = "fix_python_runtime_or_test"
            plan.project_kind = "python"
            plan.include_import_graph = True
            plan.include_tests = True
            plan.include_nearby_files = True
            plan.include_config_files = True
            plan.include_runtime_entrypoints = True
            plan.max_depth = 2
            plan.max_files = 35
            plan.notes.extend([
                "优先修复 traceback 指向的源码文件",
                "必要时查看调用方和测试文件",
                "不要为了通过测试而跳过真实逻辑",
                "只做最小修改",
            ])
            return plan

        # =====================================================
        # 5. 通用：syntax/runtime
        # =====================================================

        if error_type in {
            "syntax_error",
            "runtime_reference_error",
        }:
            plan.strategy = "fix_runtime_or_syntax_error"
            plan.include_import_graph = True
            plan.include_tests = True
            plan.include_nearby_files = True
            plan.include_config_files = True
            plan.max_depth = 1
            plan.max_files = 25
            plan.notes.extend([
                "优先修复 stderr / traceback 指向的源码文件",
                "必要时查看测试文件",
                "只做最小修改",
            ])
            return plan

        # =====================================================
        # 6. fallback
        # =====================================================

        plan.notes.extend([
            "基于错误日志做最小修复",
            "只修改必要文件",
            "不要重写无关代码",
            "修复后必须重新执行失败命令",
        ])
        return plan

    def _detect_project_kind(
        self,
        ctx: FailureContext,
        diagnosis: FailureDiagnosis,
        command: str,
    ) -> str:
        likely_files = list(diagnosis.likely_files or [])
        related_files = list(ctx.related_files or [])

        text = " ".join([
            command or "",
            ctx.stdout or "",
            ctx.stderr or "",
            diagnosis.error_type or "",
            " ".join(likely_files),
            " ".join(related_files),
        ]).lower()

        if any(x in text for x in [
            "react",
            "vite",
            "tsx",
            "jsx",
            "testing-library",
            "vitest",
            "jest",
            "typescript",
            "tsc",
            "npm",
            "pnpm",
            "yarn",
            "package.json",
        ]):
            return "frontend"

        if any(x in text for x in [
            "python",
            "pytest",
            "traceback",
            "pyproject.toml",
            "requirements.txt",
            ".py",
        ]):
            return "python"

        return "unknown"

    def _unique(self, items: List[str]) -> List[str]:
        result = []
        seen = set()

        for item in items:
            if not item:
                continue

            normalized = str(item).replace("\\", "/").strip()

            if normalized not in seen:
                seen.add(normalized)
                result.append(normalized)

        return result