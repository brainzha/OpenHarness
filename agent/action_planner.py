from typing import Dict, List, Any, Optional


class ActionPlanner:
    """
    ActionPlanner

    职责：
    1. 将高层 Step（任务描述）转换成可执行的 Action 列表
    2. 输出标准化结构，供 Policy / Sandbox / Resume 使用
    3. 避免把自然语言直接当 bash 命令执行

    输入：
    step = {
        "id": 1,
        "name": "项目初始化与基础架构配置",
        "description": "使用 Vite 初始化 React 18 + TypeScript 项目..."
    }

    输出：
    [
        {
            "type": "bash",
            "command": "npm create vite@latest webapp -- --template react-ts --yes",
            "cwd": ".",
            "files": [],
            "step_id": 1,
            "precondition": {
                "path_not_exists": "webapp/package.json"
            }
        },
        ...
    ]
    """

    def __init__(self):
        pass

    def create_actions(self, step: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        将一个 Step 转换成多个可执行 Action

        参数：
            step (dict)

        返回：
            List[dict]
        """
        description = step.get("description", "")
        step_id = step.get("id")
        step_name = step.get("name", "")

        actions = []

        # -----------------------------
        # Rule-based 基础版本（可先跑通）
        # 后续可升级：LLM Action Planner
        # -----------------------------

        # 初始化 React + Vite 项目
        if "Vite" in description or "React" in description:
            actions.append(
                self._build_bash_action(
                    command="npm create vite@latest webapp -- --template react-ts --yes",
                    step_id=step_id,
                    cwd=".",
                    precondition={"path_not_exists": "webapp/package.json"},
                )
            )
            actions.append(
                self._build_bash_action(
                    command="npm install",
                    step_id=step_id,
                    cwd="webapp",
                    precondition={"path_exists": "webapp/package.json"},
                )
            )

        # ESLint 配置
        if "ESLint" in description:
            actions.append(
                self._build_bash_action(
                    command="npm install -D eslint",
                    step_id=step_id,
                    cwd="webapp",
                    precondition={"path_not_exists": "webapp/node_modules/eslint"},
                )
            )

        # Prettier 配置
        if "Prettier" in description:
            actions.append(
                self._build_bash_action(
                    command="npm install -D prettier",
                    step_id=step_id,
                    cwd="webapp",
                    precondition={"path_not_exists": "webapp/node_modules/prettier"},
                )
            )

        # 如果没有命中任何规则
        if not actions:
            actions.append(
                self._build_bash_action(
                    command=f'echo "No executable action matched: {step_name}"',
                    step_id=step_id,
                    cwd=".",
                )
            )

        return actions
    
    def _build_bash_action(
        self,
        command: str,
        step_id: Any,
        cwd: str = ".",
        files: Optional[List[str]] = None,
        precondition: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        构造标准 bash action

        参数：
            command      - 要执行的 shell 命令
            step_id      - 所属 step 的 id
            cwd          - 工作目录，默认 "."
            files        - 关联文件列表，默认 []
            precondition - 执行前置条件，例如：
                           {"path_not_exists": "webapp/package.json"}
                           {"path_exists":     "webapp/package.json"}
        """
        return {
            "type": "bash",
            "command": command,
            "cwd": cwd,
            "files": files if files is not None else [],
            "step_id": step_id,
            "precondition": precondition if precondition is not None else {},
        }
        
    def compile_task_result_to_actions(
        self,
        task_result,
        step
    ):
        actions = []

        step_id = step.get("id")

        for file in task_result.get("files", []):
            file_path = file["path"]
            content = file["content"]

            command = f"""
mkdir -p $(dirname "{file_path}")

cat > "{file_path}" << 'EOF'
{content}
EOF
"""

            actions.append(
                self._build_bash_action(
                    command=command,
                    step_id=step_id,
                    cwd="."
                )
            )

        for cmd in task_result.get("commands", []):
            actions.append(
                self._build_bash_action(
                    command=cmd,
                    step_id=step_id,
                    cwd="."
                )
            )

        print(f"[ActionPlanner] actions: {actions}")

        return actions