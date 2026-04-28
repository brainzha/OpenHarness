from typing import Dict, List,Any 
import json
class Planner:
    """
    战略层规划器

    职责：
    Goal
        ↓
    Step Plan（稳定、可恢复）

    重点：
    1. 在 Planner 阶段直接生成：
       - step
       - file_paths

    2. 不再在 runtime 调用：
       _generate_file_paths()

    3. full_plan 一旦生成：
       永久固化（Resume 安全）
    """

    def __init__(self, model):
        self.model = model

    def create_plan(self, goal: str):
        """
        Goal -> Full Plan（包含 file_paths）

        输出格式：

        [
          {
            "id": 1,
            "name": "Create Base Types",
            "description": "创建基础类型定义",
            "file_paths": [
              "src/types/index.ts",
              "src/api/index.ts"
            ]
          }
        ]
        """

        prompt = self._build_plan_prompt(goal)

        print(f"[Planner] planning goal: {goal}")

        llm_output = self.model.execute_task(
            task_description=prompt,
            context=""
        )

        print(f"[Planner] raw output: {llm_output}")

        try:
            plan = json.loads(llm_output)

            # 基础兜底校验（非常重要）
            validated_plan = self._validate_plan(plan)
            print(f"validated_plan {validated_plan}")
            print(
                f"[Planner] plan created: "
                f"{len(validated_plan)} steps"
            )

            return validated_plan

        except Exception as e:
            raise Exception(
                f"Planner create_plan failed: {str(e)}"
            )

    def _build_plan_prompt(self, goal: str):
        """
        强约束 Prompt（非常关键）

        强制模型一次性输出：
        Step + File Paths
        """

        return f"""
你是一个专业的软件架构规划器。

你的任务是：

根据用户目标（Goal），
生成一个稳定、可执行、可 Resume 的开发计划。

要求：

1. 必须拆分成多个 Step
2. 每个 Step 必须包含：
   - id
   - name
   - description
   - file_paths

3. file_paths 必须：
   - 稳定
   - 合理
   - 不重复
   - 符合工程目录结构
   - 所有文件统一放在 ./webapp 下

4. 不要生成文件内容
5. 不要输出解释
6. 只返回 JSON 数组
7. 严格保证 JSON 可被 json.loads()

输出格式：

[
  {{
    "id": 1,
    "name": "Create Base Types",
    "description": "创建基础类型文件",
    "file_paths": [
      "src/types/index.ts",
      "src/api/index.ts"
    ]
  }}
]

用户目标：

{goal}
"""

    def _validate_plan(self, plan):
        """
        兜底校验（生产环境必须有）

        防止：
        - LLM 漏字段
        - file_paths 缺失
        - 格式错误
        """

        if not isinstance(plan, list):
            raise Exception("plan must be list")

        validated = []

        for idx, step in enumerate(plan):
            if not isinstance(step, dict):
                raise Exception(
                    f"step[{idx}] must be dict"
                )

            validated.append({
                "id": step.get("id", idx + 1),
                "name": step.get("name", f"Step {idx+1}"),
                "description": step.get(
                    "description",
                    ""
                ),
                "file_paths": step.get(
                    "file_paths",
                    []
                )
            })
        return validated
    
    