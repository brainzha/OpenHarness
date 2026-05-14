from typing import Dict, List, Any
import json
from agent.prompts.builders.plan_prompt import PlanPromptBuilder

class PlanAgent:
    """
    Production-grade PlannerAgent

    Goal
        ↓
    Execution DAG Plan
    """

    VALID_EXECUTORS = {
        "shell",
        "codegen",
        "test",
        "noop",
    }

    def __init__(self, model,config):
        self.model = model
        self.config = config
        self.prompt_builder = PlanPromptBuilder(
            agents_md=self.config.get("agents", "")
        )

    def create_plan(self, goal: str):

        system_prompt = self.prompt_builder.build_system_prompt()
        user_message = self.prompt_builder.build_user_message(goal=goal)
        print(f"[Planner] planning goal:\n{goal}")

        llm_output = self.model.generate(
            system_prompt=system_prompt,
            user_message=user_message,
            stream=True,
        )

        print(f"[Planner] raw output:\n{llm_output}")

        try:
            plan = json.loads(llm_output)
            validated = self._validate_plan(plan)

            print(f"[Planner] {len(validated['data'])} steps")

            return validated

        except Exception as e:
            raise Exception(f"Planner create_plan failed: {e}")

    def build_planner_system_prompt(self) -> str:
        return f"""
    {self.config.get("agents","")}

    ==================================================
    # Planner Role
    ==================================================

    你是 OpenHarness Runtime 的 Planner。

    你的职责是：

    - 将用户目标拆解为 DAG 执行计划
    - 只负责规划，不负责写代码
    - 不生成具体文件内容
    - 不生成解释
    - 不生成 Markdown
    - 输出严格 JSON

    计划必须满足：

    - 节点清晰
    - 依赖合法
    - 可恢复
    - 可重试
    - 可并行
    - 非交互式
    """
    
    
    def build_planner_user_message(self, goal: str) -> str:
        return f"""
    ==================================================
    # 用户目标
    ==================================================

    {goal}

    ==================================================
    # 输出格式
    ==================================================

    请返回严格 JSON：

    {{
    "version": 1,
    "data": [
        {{
        "id": "project_structure",
        "name": "生成项目结构",
        "description": "当前节点的目标描述",
        "type": "project_structure",
        "executor": "codegen",
        "command": [],
        "depends_on": [],
        "outputs": [
            "./webapp/package.json"
        ]
        }}
    ]
    }}

    ==================================================
    # 字段要求
    ==================================================

    每个节点必须包含：

    - id
    - name
    - description
    - type
    - executor
    - command
    - depends_on
    - outputs

    executor 只能是：

    - shell
    - codegen
    - test
    - noop

    要求：

    - codegen 节点 command 必须为 []
    - shell/test 节点 command 必须为 list
    - outputs 必须位于 ./webapp 下
    - depends_on 必须形成合法 DAG
    - 禁止 npm create vite
    - 禁止 npx create-vite
    - 禁止 create-react-app
    - 禁止交互式命令
    """

    def _validate_plan(
        self,
        plan: Dict[str, Any],
    ) -> Dict[str, Any]:

        if not isinstance(plan, dict):
            raise Exception("plan must be dict")

        if "data" not in plan:
            raise Exception("missing data")

        if not isinstance(plan["data"], list):
            raise Exception("data must be list")

        validated_steps = []
        all_ids = set()

        for idx, step in enumerate(plan["data"]):

            if not isinstance(step, dict):
                raise Exception(f"step[{idx}] must be dict")

            step_id = str(step.get("id", f"step_{idx}")).strip()

            if not step_id:
                raise Exception(f"step[{idx}] id cannot be empty")

            if step_id in all_ids:
                raise Exception(f"duplicate step id: {step_id}")

            all_ids.add(step_id)

            executor = step.get("executor")

            # 兼容旧 plan：如果没有 executor，则从旧 type 推断
            if not executor:
                old_type = step.get("type", "codegen")
                executor = old_type if old_type in self.VALID_EXECUTORS else "codegen"

            if executor not in self.VALID_EXECUTORS:
                raise Exception(
                    f"invalid executor for step {step_id}: {executor}"
                )

            command = step.get("command", [])

            if isinstance(command, str):
                command = [command]

            if not isinstance(command, list):
                raise Exception(
                    f"command must be list for step {step_id}"
                )

            depends_on = step.get("depends_on", [])

            if isinstance(depends_on, str):
                depends_on = [depends_on]

            if not isinstance(depends_on, list):
                raise Exception(
                    f"depends_on must be list for step {step_id}"
                )

            outputs = step.get("outputs", [])

            if isinstance(outputs, str):
                outputs = [outputs]

            if not isinstance(outputs, list):
                raise Exception(
                    f"outputs must be list for step {step_id}"
                )

            for output in outputs:
                if not isinstance(output, str):
                    raise Exception(
                        f"output path must be string in step {step_id}"
                    )

                if not output.startswith("./webapp/") and not output.startswith("webapp/"):
                    raise Exception(
                        f"output path must be under ./webapp: {output}"
                    )

            if executor == "shell" and not command:
                raise Exception(
                    f"shell step must have command: {step_id}"
                )

            if executor == "noop":
                command = []

            validated_steps.append(
                {
                    "id": step_id,
                    "name": step.get("name", step_id),
                    "description": step.get("description", ""),
                    "type": step.get("type", "code_generation"),
                    "executor": executor,
                    "command": command,
                    "depends_on": depends_on,
                    "outputs": outputs,
                }
            )

        self._validate_dependencies(validated_steps)
        self._validate_no_cycles(validated_steps)

        return {
            "version": plan.get("version", 1),
            "data": validated_steps,
        }

    def _validate_dependencies(
        self,
        steps: List[Dict[str, Any]],
    ) -> None:

        all_ids = {step["id"] for step in steps}

        for step in steps:
            for dep in step["depends_on"]:
                if dep not in all_ids:
                    raise Exception(
                        f"unknown dependency: {dep}"
                    )

                if dep == step["id"]:
                    raise Exception(
                        f"step cannot depend on itself: {step['id']}"
                    )

    def _validate_no_cycles(
        self,
        steps: List[Dict[str, Any]],
    ) -> None:

        graph = {
            step["id"]: step["depends_on"]
            for step in steps
        }

        visiting = set()
        visited = set()

        def dfs(node_id: str):
            if node_id in visiting:
                raise Exception(
                    f"cycle detected at step: {node_id}"
                )

            if node_id in visited:
                return

            visiting.add(node_id)

            for dep in graph.get(node_id, []):
                dfs(dep)

            visiting.remove(node_id)
            visited.add(node_id)

        for step_id in graph:
            dfs(step_id)