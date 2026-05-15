# runtime/repair/diagnoser.py

import re
from typing import List

from .failure_context import FailureContext, FailureDiagnosis


class FailureDiagnoser:
    """
    根据 stderr / stdout 做第一层规则诊断。

    注意：
    - 这里不调用 LLM
    - 只做快速、稳定、可解释的错误分类
    """

    TS_IMPORT_ERROR = re.compile(
        r"Module ['\"](.+?)['\"] has no exported member ['\"]?(.+?)['\"]?",
        re.IGNORECASE,
    )

    TS_NO_EXPORTED_MEMBER = re.compile(
        r"has no exported member ['\"]?(.+?)['\"]?",
        re.IGNORECASE,
    )

    FILE_LINE_ERROR = re.compile(
        r"([A-Za-z0-9_\-./\\]+)\((\d+),(\d+)\)|([A-Za-z0-9_\-./\\]+):(\d+):(\d+)"
    )

    MODULE_NOT_FOUND = re.compile(
        r"Cannot find module ['\"](.+?)['\"]|Module not found",
        re.IGNORECASE,
    )

    PACKAGE_MISSING = re.compile(
        r"Cannot find package ['\"](.+?)['\"]|Could not resolve ['\"](.+?)['\"]",
        re.IGNORECASE,
    )

    def diagnose(self, ctx: FailureContext) -> FailureDiagnosis:
        log = "\n".join(
            [
                ctx.stdout or "",
                ctx.stderr or "",
            ]
        )

        files = self._extract_files(log)

        if "TS2614" in log or self.TS_IMPORT_ERROR.search(log):
            return FailureDiagnosis(
                error_type="typescript_import_export_mismatch",
                summary="TypeScript 导入导出不匹配，通常是 named import 与 default export 不一致。",
                likely_files=files,
                hints=[
                    "检查 import { X } 是否应该改成 import X",
                    "检查目标文件是否缺少 export",
                    "优先修复引用方和被引用模块的导出方式",
                ],
                confidence=0.9,
            )

        if "TS2305" in log or self.TS_NO_EXPORTED_MEMBER.search(log):
            return FailureDiagnosis(
                error_type="typescript_missing_export",
                summary="TypeScript 类型或成员未导出。",
                likely_files=files,
                hints=[
                    "检查 types/index.ts 是否导出了对应类型",
                    "检查命名是否不一致，例如 FilterType / FilterStatus",
                    "优先保持全项目类型命名统一",
                ],
                confidence=0.9,
            )

        if self.MODULE_NOT_FOUND.search(log):
            return FailureDiagnosis(
                error_type="module_not_found",
                summary="模块路径或文件不存在。",
                likely_files=files,
                hints=[
                    "检查相对路径是否正确",
                    "检查文件是否实际生成",
                    "检查 index.ts 是否重新导出模块",
                ],
                confidence=0.85,
            )

        if self.PACKAGE_MISSING.search(log):
            return FailureDiagnosis(
                error_type="missing_dependency",
                summary="依赖缺失或包未安装。",
                likely_files=files,
                hints=[
                    "检查 package.json dependencies / devDependencies",
                    "必要时追加 npm install 命令",
                ],
                confidence=0.8,
            )

        if "SyntaxError" in log:
            return FailureDiagnosis(
                error_type="syntax_error",
                summary="代码存在语法错误。",
                likely_files=files,
                hints=[
                    "检查括号、引号、逗号、export/import 语法",
                ],
                confidence=0.75,
            )
        if "Element type is invalid" in log:
            return FailureDiagnosis(
                error_type="react_element_type_invalid",
                summary="React 组件为 undefined，通常是组件 import/export 不匹配，或父组件引用了未正确导出的子组件。",
                likely_files=files,
                hints=[
                    "不要只修 stack trace 指向的文件",
                    "优先检查 App.tsx 直接导入的组件",
                    "继续检查子组件内部 import/export",
                    "重点检查 default export 和 named import 是否混用",
                ],
                confidence=0.9,
            )
        if "TestingLibraryElementError" in log or "Unable to find an accessible element" in log:
            if not files:
                files = self._extract_test_files(log)

            return FailureDiagnosis(
                error_type="testing_library_query_failed",
                summary="Testing Library 查询不到预期元素，可能是组件渲染状态、测试前置条件或可访问性属性不匹配。",
                likely_files=files,
                hints=[
                    "优先读取失败测试文件",
                    "读取被测试入口组件",
                    "不要优先修改测试绕过问题",
                    "检查组件是否按预期渲染目标元素",
                ],
                confidence=0.85,
            )

        if "ReferenceError" in log:
            return FailureDiagnosis(
                error_type="runtime_reference_error",
                summary="运行时引用了未定义变量。",
                likely_files=files,
                hints=[
                    "检查变量声明、导入和作用域",
                ],
                confidence=0.7,
            )

        return FailureDiagnosis(
            error_type="unknown",
            summary="未知失败，需要结合完整日志和相关文件由模型进一步判断。",
            likely_files=files,
            hints=[
                "读取 stderr 中出现的文件",
                "只修改与错误相关的最小文件集合",
                "修复后重新运行原始失败命令",
            ],
            confidence=0.4,
        )
    def _extract_test_files(self, log: str) -> List[str]:
        files = []

        for m in re.finditer(r"(src/[A-Za-z0-9_\-./]+\.test\.(?:tsx|ts))", log):
            path = m.group(1)
            if path not in files:
                files.append(path)

        return files

    def _extract_files(self, log: str) -> List[str]:
        files = []

        for match in self.FILE_LINE_ERROR.finditer(log):
            path = match.group(1) or match.group(4)
            if not path:
                continue

            path = path.replace("\\", "/")

            # 过滤 node_modules / ANSI 残片 / 数字
            if "node_modules" in path:
                continue
            if path.isdigit():
                continue
            if "24m/" in path or "90m/" in path:
                continue

            # 只保留 src 下源码
            idx = path.find("/src/")
            if idx >= 0:
                path = path[idx + 1:]  # src/App.tsx

            if not path.startswith("src/"):
                continue

            if path not in files:
                files.append(path)

        return files