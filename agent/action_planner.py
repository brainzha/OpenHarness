import json
from typing import Dict, List, Any, Optional


class ActionPlanner:
    """
    ActionPlanner

    职责：
    -----------------------------------
    1. Step -> Structured Task Result
    2. Task Result -> Safe Executable Actions
    3. 不允许 LLM 直接输出危险 bash
    4. 生成标准化 Action IR

    架构：
    -----------------------------------
    Step
      ↓
    LLM Planning
      ↓
    Task Result (IR)
      ↓
    compile_task_result_to_actions()
      ↓
    Runtime Actions
    """

    def __init__(self,model):
        self.model = model

    def create_actions(self, step: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Step -> Actions

        流程：
        -----------------------------------
        Step
          ↓
        LLM生成 TaskResult(IR)
          ↓
        编译成标准 Actions
        """

        print(
            f"[ActionPlanner] creating actions "
            f"for step={step.get('id')}"
        )
        # 1. LLM生成结构化任务
        task_result = self._generate_task_result(
            step
        )
        
        # 2. IR -> Runtime Actions
        actions = self.compile_task_result_to_actions(
            task_result,
            step,
        )

        return actions

    
    # =====================================================
    # LLM Planning
    # =====================================================

    def _generate_task_result(
        self,
        step: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        使用 LLM:
        Step -> Structured Task Result
        """
        print(f"[ActionPlanner] generate task")
        prompt = self._build_action_prompt(step)
        
        response = self.model.execute_task(
            task_description=prompt,
            context="")

        try:
            result = json.loads(response)

        except Exception as e:
            raise Exception(
                f"[ActionPlanner] invalid JSON response: {e}\n"
                f"response={response}"
            )

        self._validate_task_result(result)

        return result

    # =====================================================
    # Prompt Builder
    # =====================================================

    def _build_action_prompt(
        self,
        step: Dict[str, Any],
    ) -> str:
        """
        构造 Action Planning Prompt
        """

        return f"""
你是 Production-grade Coding Agent 的 Action Planner。

你的任务：
将一个高层 Step 转换成结构化 Task Result。

Step:
{json.dumps(step, ensure_ascii=False, indent=2)}

你必须输出 JSON：

{{
  "files": [
    {{
      "path": "src/App.tsx",
      "content": "..."
    }}
  ],
  "commands": [
    "npm install",
    "npm run build"
  ]
}}
    要求：

1. 只输出 JSON
2. 不允许 markdown
3. 不允许解释
4. commands 必须安全
5. files 必须是完整文件
6. 不允许 rm -rf
7. 不允许危险 shell
8. 所有输出必须可执行
"""
    
    # =====================================================
    # IR Validation
    # =====================================================
    def _validate_task_result(
        self,
        result: Dict[str, Any],
    ):
        """
        校验 LLM 输出
        """

        if not isinstance(result, dict):
            raise ValueError(
                "task_result must be dict"
            )

        if "files" not in result:
            result["files"] = []

        if "commands" not in result:
            result["commands"] = []

        if not isinstance(result["files"], list):
            raise ValueError(
                "files must be list"
            )

        if not isinstance(result["commands"], list):
            raise ValueError(
                "commands must be list"
            )
            
    def compile_task_result_to_actions(
        self,
        task_result: Dict[str, Any],
        step: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """
        Task Result -> Runtime Actions
        """

        actions = []

        step_id = step.get("id")

        # ---------------------------------------------
        # FILE ACTIONS
        # ---------------------------------------------

        for file in task_result.get("files", []):

            file_path = file["path"]
            content = file["content"]

            command = f'''
mkdir -p $(dirname "{file_path}")

cat > "{file_path}" << 'EOF'
{content}
EOF
'''

            actions.append(
                self._build_bash_action(
                    command=command,
                    step_id=step_id,
                    cwd=".",
                    files=[file_path],
                    precondition={},
                )
            )
        # ---------------------------------------------
        # COMMAND ACTIONS
        # ---------------------------------------------

        for cmd in task_result.get("commands", []):

            actions.append(
                self._build_bash_action(
                    command=cmd,
                    step_id=step_id,
                    cwd=".",
                    files=[],
                    precondition={},
                )
            )

        print(
            f"[ActionPlanner] generated "
            f"{len(actions)} actions"
        )

        return actions
    
    
    # =====================================================
    # Action Builder
    # =====================================================

    def _build_bash_action(
        self,
        command: str,
        step_id: Any,
        cwd: str = ".",
        files: Optional[List[str]] = None,
        precondition: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        标准化 Action
        """

        return {
            "type": "bash",
            "command": command,
            "cwd": cwd,
            "files": files or [],
            "step_id": step_id,
            "precondition": precondition or {},
        }