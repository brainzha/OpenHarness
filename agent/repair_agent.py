# agent/repair_agent.py

import json
import re
from typing import Any, Dict, List

from agent.prompts.builders.repair_prompt import RepairPromptBuilder


class RepairAgent:
    def __init__(self, model, agents_md: str = ""):
        self.model = model
        self.prompt_builder = RepairPromptBuilder(agents_md=agents_md)

    # =====================================================
    # High-level flow
    # =====================================================

    def run_user_repair(
        self,
        goal: str,
        repair_request: str,
        state,
        sandbox,
        workspace_root: str,
        file_registry=None,
    ) -> Dict[str, Any]:
        context = self._build_user_repair_context(
            goal=goal,
            repair_request=repair_request,
            state=state,
            workspace_root=workspace_root,
            file_registry=file_registry,
        )

        action = self.generate_user_repair(
            repair_request=repair_request,
            context=context,
        )

        apply_result = self._apply_repair_action(
            action=action,
            sandbox=sandbox,
            workspace_root=workspace_root,
        )

        verify_result = self._verify_repair(
            action=action,
            sandbox=sandbox,
            workspace_root=workspace_root,
        )

        success = (
            apply_result.get("success", False)
            and verify_result.get("success", True)
        )

        return {
            "success": success,
            "mode": "user_repair",
            "summary": action.get("summary", ""),
            "action": action,
            "apply": apply_result,
            "verify": verify_result,
            "error": None if success else (
                apply_result.get("error")
                or verify_result.get("error")
            ),
        }

    # =====================================================
    # Generate only
    # =====================================================

    def generate_error_repair(
        self,
        context: Dict[str, Any],
    ) -> Dict[str, Any]:
        prompt = self.prompt_builder.build_error_repair_prompt(
            context=context,
        )
        raw = self._call_model(prompt)
        return self._parse_json(raw)

    def generate_user_repair(
        self,
        repair_request: str,
        context: Dict[str, Any],
    ) -> Dict[str, Any]:
        system_prompt = self.prompt_builder.build_system_prompt()

        user_message = self.prompt_builder.build_user_repair_prompt(
            repair_request=repair_request,
            context=context,
        )
        print(f"[RepairAgent] system prompt {system_prompt}")
        print(f"[RepairAgent] user message {user_message}")
        raw = self._call_model(
            user_message=user_message,
            system_prompt=system_prompt,
        )

        return self._parse_json(raw)
    
    # =====================================================
    # Context
    # =====================================================

    def _build_user_repair_context(
        self,
        goal: str,
        repair_request: str,
        state,
        workspace_root: str,
        file_registry=None,
    ) -> Dict[str, Any]:
        recent_files = self._safe_list_files(file_registry)

        project_kind = self._infer_project_kind(
            goal=goal,
            repair_request=repair_request,
            state=state,
            recent_files=recent_files,
        )

        return {
            "mode": "user_repair",
            "project_kind": project_kind,
            "goal": goal,
            "repair_request": repair_request,
            "workspace_root": workspace_root,
            "session_id": getattr(state, "session_id", None),
            "state_status": str(getattr(state, "status", "")),
            "last_output": getattr(state, "last_output", None),
            "last_error": getattr(state, "last_error", None),
            "recent_files": recent_files,
        }

    def _safe_list_files(self, file_registry) -> List[str]:
        if file_registry is None:
            return []

        try:
            if hasattr(file_registry, "list_files"):
                return list(file_registry.list_files())

            if hasattr(file_registry, "get_all_files"):
                return list(file_registry.get_all_files())

        except Exception:
            return []

        return []

    def _infer_project_kind(
        self,
        goal: str,
        repair_request: str,
        state,
        recent_files: List[str],
    ) -> str:
        text = " ".join([
            goal or "",
            repair_request or "",
            str(getattr(state, "last_error", "") or ""),
            str(getattr(state, "last_output", "") or ""),
            " ".join(recent_files or []),
        ]).lower()

        if any(x in text for x in [
            "react", "vite", "tsx", "jsx", "typescript",
            "npm", "pnpm", "yarn", "package.json",
            "前端", "页面", "组件", "按钮", "样式", "ui", "ux",
        ]):
            return "frontend"

        if any(x in text for x in [
            "python", "pytest", "traceback", "fastapi", "flask",
            "django", "requirements.txt", "pyproject.toml",
            ".py", "后端", "接口", "api", "数据库", "500",
        ]):
            return "python"

        return "unknown"

    # =====================================================
    # Apply / verify
    # =====================================================

    def _apply_repair_action(
        self,
        action: Dict[str, Any],
        sandbox,
        workspace_root: str,
    ) -> Dict[str, Any]:
        files = action.get("files", [])
        commands = action.get("commands", [])

        if not commands:
            result = sandbox.apply({
                "type": "bash",
                "files": files,
                "command": "",
                "cwd": workspace_root,
            })
            return self._normalize_result(result)

        results = []
        current_files = files

        for command in commands:
            result = self._normalize_result(
                sandbox.apply({
                    "type": "bash",
                    "files": current_files,
                    "command": command,
                    "cwd": workspace_root,
                })
            )

            results.append(result)

            if not result.get("success"):
                return {
                    "success": False,
                    "results": results,
                    "error": result.get("error", ""),
                }

            current_files = []

        return {
            "success": True,
            "results": results,
            "error": "",
        }

    def _verify_repair(
        self,
        action: Dict[str, Any],
        sandbox,
        workspace_root: str,
    ) -> Dict[str, Any]:
        verify_commands = action.get("verify_commands", [])

        if not verify_commands:
            return {
                "success": True,
                "results": [],
                "message": "No verify_commands provided",
            }

        results = []

        for command in verify_commands:
            result = self._normalize_result(
                sandbox.apply({
                    "type": "bash",
                    "files": [],
                    "command": command,
                    "cwd": workspace_root,
                })
            )

            results.append(result)

            if not result.get("success"):
                return {
                    "success": False,
                    "results": results,
                    "error": result.get("error", ""),
                }

        return {
            "success": True,
            "results": results,
            "error": "",
        }

    def _normalize_result(self, result: Any) -> Dict[str, Any]:
        if result is None:
            return {
                "success": False,
                "error": "Sandbox returned None",
            }

        if isinstance(result, dict):
            success = bool(
                result.get("success")
                or result.get("ok")
                or result.get("returncode") == 0
            )

            return {
                "success": success,
                "stdout": result.get("stdout", ""),
                "stderr": result.get("stderr", ""),
                "error": result.get("error") or result.get("stderr") or "",
                "raw": result,
            }

        if hasattr(result, "success"):
            success = bool(getattr(result, "success"))

            return {
                "success": success,
                "stdout": getattr(result, "stdout", ""),
                "stderr": getattr(result, "stderr", ""),
                "error": getattr(result, "error", None)
                or getattr(result, "stderr", ""),
                "raw": result.to_dict() if hasattr(result, "to_dict") else str(result),
            }

        return {
            "success": False,
            "error": f"Unknown sandbox result type: {type(result)}",
            "raw": str(result),
        }

    # =====================================================
    # Model / JSON parsing
    # =====================================================
    def _call_model(self, system_prompt: str,user_message: str,stream:bool = True) -> str:
        
        if hasattr(self.model, "generate"):
            return self.model.generate(
                system_prompt=system_prompt,
                user_message=user_message,
                stream=stream,
            )

        if hasattr(self.model, "invoke"):
            result = self.model.invoke(prompt)

            if isinstance(result, str):
                return result

            if hasattr(result, "content"):
                return result.content

            return str(result)

        if callable(self.model):
            return self.model(prompt)

        raise TypeError("model must support generate(), invoke(), or be callable")

    def _parse_json(self, text: str) -> Dict[str, Any]:
        if not text:
            raise ValueError("RepairAgent returned empty response")

        raw = self._strip_code_fence(text.strip())

        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            match = re.search(r"\{[\s\S]*\}", raw)
            if not match:
                raise ValueError(f"RepairAgent returned invalid JSON:\n{text}")
            data = json.loads(match.group(0))

        return self._normalize_action(data)

    def _strip_code_fence(self, text: str) -> str:
        if not text.startswith("```"):
            return text

        text = re.sub(r"^```(?:json)?", "", text).strip()
        text = re.sub(r"```$", "", text).strip()
        return text

    def _normalize_action(
        self,
        action: Dict[str, Any],
    ) -> Dict[str, Any]:
        if not isinstance(action, dict):
            raise ValueError(f"Repair action must be dict, got {type(action)}")

        return {
            "files": self._normalize_files(action.get("files", [])),
            "commands": self._normalize_str_list(action.get("commands", [])),
            "verify_commands": self._normalize_str_list(
                action.get("verify_commands", [])
            ),
            "summary": str(action.get("summary", "") or "").strip(),
        }

    def _normalize_files(
        self,
        files: Any,
    ) -> List[Dict[str, str]]:
        if not isinstance(files, list):
            return []

        normalized = []

        for file in files:
            if not isinstance(file, dict):
                continue

            path = file.get("path")
            content = file.get("content")

            if not path:
                continue

            normalized.append({
                "path": str(path).replace("\\", "/").strip(),
                "content": "" if content is None else str(content),
            })

        return normalized

    def _normalize_str_list(self, value: Any) -> List[str]:
        if value is None:
            return []

        if isinstance(value, str):
            return [value.strip()] if value.strip() else []

        if not isinstance(value, list):
            return []

        result = []

        for item in value:
            text = str(item or "").strip()

            if text:
                result.append(text)

        return result