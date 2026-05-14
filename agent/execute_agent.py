import json
import os
from typing import Any, Dict, Optional,List
from agent.prompts.builders.execute_prompt import ExecutePromptBuilder
from agent.prompts.builders.repair_prompt import RepairPromptBuilder

class ExecuteAgent:
    """
    ExecuteAgent

    职责：
    - 构建 codegen 阶段的 system prompt
    - 构建 codegen 阶段的 user_message
    - 调用模型生成代码 JSON
    - 不负责解析 JSON
    - 不负责写文件
    - 不负责执行 shell
    - 不负责 DAG 调度
    """
    def __init__(
        self,
        model,
        agents_md: str = "",
        agents_path: Optional[str] = "AGENTS.md",
    ):
        self.model = model
        self.agents_path = agents_path
        self.agents_md = agents_md or self._load_agents_md(agents_path)
        
        self.execute_prompt_builder = ExecutePromptBuilder(
            agents_md=self.agents_md
        )

        self.repair_prompt_builder = RepairPromptBuilder(
            agents_md=self.agents_md
        )
        
    # =====================================================
    # Public API
    # =====================================================

    def generate_codegen(
        self,
        step: Dict[str, Any],
        workspace_tree: str = "",
        stream: bool = True,
        max_tokens: int = 8192,
        temperature: float = 0.2,
    ) -> str:
        """
        给 NodeExecutor 调用的 codegen 入口。

        输入：
        - step: 当前 DAG node.step
        - workspace_tree: 当前项目文件树

        输出：
        - 模型原始字符串响应
        """

        system_prompt = self.execute_prompt_builder.build_system_prompt()

        user_message = self.execute_prompt_builder.build_user_message(
            step=step,
            workspace_tree=workspace_tree,
        )
        
        return self.generate(
            system_prompt = system_prompt,
            user_message=user_message,
            stream=stream,
            max_tokens=max_tokens,
            temperature=temperature,
        )
            
    def generate_repair(
        self,
        ctx,
        diagnosis,
        plan,
        workspace_tree: str = "",
        stream: bool = True,
        max_tokens: int = 8192,
        temperature: float = 0.2,
        file_context: str = "",
        extra_rules: Optional[List[str]] = None,
        ) -> Dict[str, Any]:
        
        system_prompt = self.repair_prompt_builder.build_system_prompt()

        user_message = self.repair_prompt_builder.build_user_message(
            ctx=ctx,
            diagnosis=diagnosis,
            plan=plan,
            workspace_tree=workspace_tree,
            file_context=file_context,
            extra_rules=extra_rules or [],
        )

        raw = self.generate(
            system_prompt=system_prompt,
            user_message=user_message,
            stream=stream,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        
        return self._parse_json_response(raw)

    def _parse_json_response(self, text: str) -> Dict[str, Any]:
        if not isinstance(text, str):
            raise TypeError("response must be string")

        cleaned = text.strip()

        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?", "", cleaned)
            cleaned = re.sub(r"```$", "", cleaned).strip()

        try:
            result = json.loads(cleaned)
        except json.JSONDecodeError:
            start = cleaned.find("{")
            end = cleaned.rfind("}")

            if start == -1 or end == -1 or end <= start:
                raise ValueError(f"invalid JSON response: {text}")

            result = json.loads(cleaned[start:end + 1])

        if not isinstance(result, dict):
            raise ValueError("repair response must be dict")

        result.setdefault("files", [])
        result.setdefault("commands", [])
        result.setdefault("summary", "")

        if not isinstance(result["files"], list):
            raise ValueError("repair response files must be list")

        if not isinstance(result["commands"], list):
            raise ValueError("repair response commands must be list")

        return result
    
    def generate(
        self,
        system_prompt:str,
        user_message: str,
        stream: bool = True,
        max_tokens: int = 8192,
        temperature: float = 0.2,
    ) -> str:
        """
        调用底层模型生成 codegen JSON。

        注意：
        - 不解析 JSON
        - 不写文件
        - 不执行命令
        """

        # print(f"[ExecuteAgent]system prompt {system_prompt} \n")
        print(f"[ExecuteAgent]user_message  {user_message} \n")
        try:
            return self.model.generate(
                system_prompt=system_prompt,
                user_message=user_message,
                stream=stream,
                max_tokens=max_tokens,
                temperature=temperature,
            )
        except TypeError:
            # 兼容你早期的 model.generate 只接收三个参数的情况
            return self.model.generate(
                system_prompt=system_prompt,
                user_message=user_message,
                stream=stream,
            )

    # =====================================================
    # Internal
    # =====================================================

    def _load_agents_md(self, path: Optional[str]) -> str:
        if not path:
            return ""

        if not os.path.exists(path):
            print(f"[ExecuteAgent] AGENTS.md not found: {path}")
            return ""

        with open(path, "r", encoding="utf-8") as f:
            return f.read()