from typing import Dict, List, Any
import json


class Planner:
    """
    Production-grade Planner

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

    def __init__(self, model):
        self.model = model

    def create_plan(self, goal: str):

        prompt = self._build_plan_prompt(goal)

        print(f"[Planner] planning goal:\n{goal}")

        llm_output = self.model.execute_task(
            task_description=prompt,
            context="",
        )

        print(f"[Planner] raw output:\n{llm_output}")

        try:
            plan = json.loads(llm_output)
            validated = self._validate_plan(plan)

            print(f"[Planner] {len(validated['data'])} steps")

            return validated

        except Exception as e:
            raise Exception(f"Planner create_plan failed: {e}")

    def _build_plan_prompt(self, goal: str):

        return f"""
You are a production-grade software architect.

Convert the user goal into a DAG-based execution plan.

Return STRICT JSON only.

Root object format:

{{
  "version": 1,
  "data": []
}}

Every step MUST contain:

- id
- name
- description
- type
- executor
- command
- depends_on
- outputs

Field semantics:

- type describes business semantics.
  Examples:
  - project_init
  - code_generation
  - styling
  - state_management
  - testing
  - build
  - validation

- executor describes how the runtime executes the step.
  Must be one of:
  - shell
  - codegen
  - test
  - noop

Rules:

1. If executor is shell, command MUST be a list of shell commands.
2. If executor is codegen, 
-command should be omitted or [].
- outputs defines the files that must be generated.
- description explains the implementation goal.
3. If executor is test, command MUST be a list of test/build commands.
4. If executor is noop, command MUST be [].
5. depends_on must form a valid DAG.
6. Independent steps should NOT depend on each other.
7. All file paths in outputs MUST be under ./webapp.
8. outputs are expected artifacts after execution.
9. Do NOT generate explanations.
10. JSON must be parseable by json.loads().

Example:

{{
  "version": 1,
  "data": [
    {{
      "id": "init_project",
      "name": "Initialize Project",
      "description": "Scaffold Vite React TypeScript project and install dependencies",
      "type": "project_init",
      "executor": "shell",
      "command": [
        "npm create vite@latest webapp -- --template react-ts",
        "cd webapp && npm install"
      ],
      "depends_on": [],
      "outputs": [
        "./webapp/package.json"
      ]
    }},
    {{
      "id": "setup_styles",
      "name": "Setup Global Styles",
      "description": "Create global CSS theme variables",
      "type": "styling",
      "executor": "codegen",
      "command": [
        
      ],
      "depends_on": [
        "init_project"
      ],
      "outputs": [
        "./webapp/src/styles/global.css"
      ]
    }}
  ]
}}

USER GOAL

{goal}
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