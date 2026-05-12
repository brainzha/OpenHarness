# runtime/repair/repair_loop.py

from typing import Any, Dict, Optional

from .diagnoser import FailureDiagnoser
from .failure_context import FailureContext
from .planner import RepairPlanner
from .patcher import RepairPatcher
from .verifier import RepairVerifier


class RepairLoop:
    """
    修复闭环。

    流程：
    1. 诊断失败原因
    2. 生成修复计划
    3. 读取相关源码上下文
    4. 调用 execute_agent.generate_repair() 生成 patch
    5. 使用 RepairPatcher 应用 patch
    6. 重新执行原失败命令验证
    """

    def __init__(
        self,
        execute_agent,
        sandbox,
        workspace_root: str = "./webapp",
        max_attempts: int = 2,
    ):
        self.execute_agent = execute_agent
        self.sandbox = sandbox
        self.workspace_root = workspace_root
        self.max_attempts = max_attempts

        self.diagnoser = FailureDiagnoser()
        self.planner = RepairPlanner()
        self.patcher = RepairPatcher(
            sandbox=sandbox,
            workspace_root=workspace_root)
        self.verifier = RepairVerifier(sandbox=sandbox)

    def try_repair(
        self,
        ctx: FailureContext,
    ) -> Dict[str, Any]:
        last_error: Optional[Dict[str, Any]] = None
        attempts = []

        for attempt in range(1, self.max_attempts + 1):
            ctx.attempt = attempt

            diagnosis = self.diagnoser.diagnose(ctx)
            plan = self.planner.create_plan(ctx, diagnosis)

            file_context = self._read_target_files(plan.target_files)
            workspace_tree = self._get_workspace_tree()

            try:
                patch = self.execute_agent.generate_repair(
                    ctx=ctx,
                    diagnosis=diagnosis,
                    plan=plan,
                    workspace_tree=workspace_tree,
                    file_context=file_context,
                )
            except Exception as e:
                last_error = {
                    "success": False,
                    "stage": "generate_repair",
                    "error": str(e),
                }
                attempts.append(
                    {
                        "attempt": attempt,
                        "diagnosis": diagnosis,
                        "plan": plan,
                        "error": last_error,
                    }
                )
                break

            apply_result = self.patcher.apply_patch(
                patch=patch,
                cwd=ctx.cwd,
            )

            if not apply_result.get("success"):
                last_error = {
                    "success": False,
                    "stage": "apply_patch",
                    "error": apply_result.get("error", "apply patch failed"),
                    "result": apply_result,
                }

                attempts.append(
                    {
                        "attempt": attempt,
                        "diagnosis": diagnosis,
                        "plan": plan,
                        "patch": patch,
                        "apply_result": apply_result,
                    }
                )

                ctx.stdout = self._extract_stdout(apply_result)
                ctx.stderr = self._extract_stderr(apply_result)
                continue

            verify_result = self.verifier.run_command(
                command=ctx.command,
                cwd=ctx.cwd,
            )

            attempts.append(
                {
                    "attempt": attempt,
                    "diagnosis": diagnosis,
                    "plan": plan,
                    "patch": patch,
                    "apply_result": apply_result,
                    "verify_result": verify_result,
                }
            )

            if verify_result.get("returncode", 1) == 0:
                return {
                    "success": True,
                    "attempt": attempt,
                    "diagnosis": diagnosis,
                    "plan": plan,
                    "patch": patch,
                    "apply_result": apply_result,
                    "verify_result": verify_result,
                    "attempts": attempts,
                    "message": "repair success",
                }

            last_error = {
                "success": False,
                "stage": "verify",
                "error": verify_result.get("stderr", "verify failed"),
                "result": verify_result,
            }

            ctx.stdout = verify_result.get("stdout", "")
            ctx.stderr = verify_result.get("stderr", "")
            ctx.returncode = verify_result.get("returncode", 1)

        return {
            "success": False,
            "attempt": self.max_attempts,
            "last_error": last_error,
            "attempts": attempts,
            "message": "repair failed",
        }

    def _read_target_files(self, files):
        blocks = []

        for path in files:
            safe_path = self._normalize_path(path)

            abs_path = self._safe_join(
                root=self.workspace_root,
                path=safe_path,
            )

            if not abs_path:
                continue

            try:
                with open(abs_path, "r", encoding="utf-8") as f:
                    content = f.read()
            except FileNotFoundError:
                content = "<missing>"
            except IsADirectoryError:
                continue
            except UnicodeDecodeError:
                content = "<binary file skipped>"

            blocks.append(
                f"\n--- FILE: {safe_path} ---\n{content}\n"
            )

        return "\n".join(blocks) if blocks else "<no related files found>"

    def _get_workspace_tree(self) -> str:
        if hasattr(self.sandbox, "get_workspace_tree"):
            try:
                return self.sandbox.get_workspace_tree()
            except Exception:
                return ""

        return ""

    def _normalize_path(self, path: str) -> str:
        normalized = str(path).replace("\\", "/").strip().lstrip("/")

        if normalized.startswith("./"):
            normalized = normalized[2:]

        if normalized.startswith("webapp/"):
            normalized = normalized[len("webapp/"):]

        return normalized

    def _safe_join(self, root: str, path: str) -> Optional[str]:
        import os

        root_abs = os.path.abspath(root)
        abs_path = os.path.abspath(os.path.join(root_abs, path))

        if not abs_path.startswith(root_abs):
            return None

        return abs_path

    def _extract_stdout(self, result: Dict[str, Any]) -> str:
        parts = []

        for item in result.get("results", []):
            raw = item.get("result", item)

            if isinstance(raw, dict):
                stdout = raw.get("stdout", "")
                if stdout:
                    parts.append(stdout)

        return "\n".join(parts)

    def _extract_stderr(self, result: Dict[str, Any]) -> str:
        parts = []

        error = result.get("error")
        if error:
            parts.append(str(error))

        for item in result.get("results", []):
            raw = item.get("result", item)

            if isinstance(raw, dict):
                stderr = raw.get("stderr", "")
                if stderr:
                    parts.append(stderr)

        return "\n".join(parts)