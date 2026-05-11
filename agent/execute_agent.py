import json
import os
from typing import Any, Dict, Optional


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
        
    EXECUTE_ROLE = """
你是 OpenHarness Runtime 的 Execute Agent。

你的职责是：

根据当前 DAG 节点的 description、outputs、当前项目结构和任务上下文，
生成完整、可运行、可构建的代码文件。

==================================================
职责边界
==================================================

你只负责：

- 当前 DAG 节点
- 当前节点 outputs 中声明的文件
- 当前节点 description 描述的实现目标

禁止：

- 修改无关文件
- 重构整个项目
- 擅自生成未声明的文件
- 擅自生成 scaffold 命令

==================================================
输出规则
==================================================

输出必须是合法 JSON 对象。

禁止输出：

- Markdown
- 解释
- 代码块
- 注释
- 多余文本

返回格式必须为：

{
  "files": [
    {
      "path": "src/App.tsx",
      "content": "完整文件内容"
    }
  ],
  "commands": [],
  "summary": "当前节点完成内容总结"
}

==================================================
文件规则
==================================================

files 中每个文件必须包含：

- path
- content

content 必须是完整文件内容。

禁止：

- patch
- diff
- 省略号
- placeholder
- TODO
- 未实现逻辑

==================================================
命令规则
==================================================

commands 必须是 list。

codegen 阶段通常 commands 为空。

如果必须返回命令，只允许返回非交互式命令。

禁止：

- npm create vite
- npx create-vite
- create-react-app
- yarn create
- pnpm create
- 任何 scaffold 命令
- 任何交互式命令

==================================================
实现原则
==================================================

优先：

- 类型安全
- 小而稳定
- 单一职责
- 可维护
- 可构建
- 可测试

避免：

- 超大文件
- 隐式副作用
- 高耦合
- 魔法逻辑
""".strip()

    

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

        user_message = self.build_codegen_user_message(
            step=step,
            workspace_tree=workspace_tree,
        )
        
        return self.generate(
            user_message=user_message,
            stream=stream,
            max_tokens=max_tokens,
            temperature=temperature,
        )

    def generate(
        self,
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

        system_prompt = self.build_system_prompt()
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

    def build_system_prompt(self) -> str:
        """
        system_prompt = AGENTS.md 全局规则 + Execute Agent Role
        """

        parts = []

        if self.agents_md:
            parts.append(self.agents_md.strip())

        parts.append(
            f"""
==================================================
# Execute Agent Role
==================================================

{self.EXECUTE_ROLE}
""".strip()
        )

        return "\n\n".join(parts).strip()

    import json


    def build_codegen_user_message(
        self,
        step,
        workspace_tree="",
    ):
        """
        构建 codegen 阶段的 user_message。

        注意：
        - 这里只放动态上下文
        - AGENTS.md 不放这里
        - system_prompt 已经包含全局规则
        """

        outputs = step.get("outputs", [])

        outputs_text = "\n".join(
            f"- {path}"
            for path in outputs
        )

        return f"""
    ==================================================
    # 当前 Codegen 节点
    ==================================================

    节点 ID：

    {step.get("id")}

    节点名称：

    {step.get("name")}

    ==================================================
    # 当前任务描述
    ==================================================

    {step.get("description", "")}

    ==================================================
    # 当前仅允许生成以下文件
    ==================================================

    {outputs_text}

    重要规则：

    - 只能生成上面列出的文件
    - 禁止生成未声明文件
    - 禁止修改无关文件
    - 所有文件必须完整
    - 所有 import 必须正确
    - 所有代码必须可运行
    - 不允许 placeholder
    - 不允许 TODO
    - 不允许省略号

    ==================================================
    # 当前项目结构
    ==================================================

    {workspace_tree or "当前 workspace 为空"}

    ==================================================
    # 当前节点完整 JSON
    ==================================================

    {json.dumps(step, ensure_ascii=False, indent=2)}

    ==================================================
    # Commands Rules
    ==================================================

    默认返回：

    "commands": []

    只有在当前 batch 必须执行命令时才返回 commands。

    禁止：

    - npm create vite
    - npx create-vite
    - create-react-app
    - 任何交互式命令

    ==================================================
    # 输出格式
    ==================================================

    返回 STRICT JSON ONLY：

    {{
    "files": [
        {{
        "path": "src/App.tsx",
        "content": "完整文件内容"
        }}
    ],
    "commands": [],
    "summary": "当前 batch 完成内容"
    }}

    ==================================================
    # Final Constraints
    ==================================================

    再次强调：

    - 只能生成 outputs 中声明的文件
    - 不允许生成额外文件
    - 文件内容必须完整
    - 所有 TypeScript 必须类型安全
    """.strip()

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