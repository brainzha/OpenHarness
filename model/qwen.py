from model.base import BaseModel
import os
import json
from typing import Generator, Optional
from openai import OpenAI


class QwenModel(BaseModel):
    """
    生产级 Qwen 模型封装（推荐版）

    功能：
    - 使用阿里云 DashScope OpenAI 兼容模式
    - 支持流式输出
    - 支持完整结果返回
    - 支持 Planner / Executor 双系统 Prompt
    - 更稳定，避免 urllib + SSE 带来的各种问题
    """

    BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"

    # =========================
    # Planner System Prompt
    # =========================
    PLAN_SYSTEM = """
你是一个专业的软件架构师 Agent。
用户会给你一个 Web 项目需求，你需要将其拆解为有序的开发任务列表。

规则：
1. 输出必须是合法 JSON 数组
2. 不允许输出 Markdown
3. 不允许输出额外解释
4. 每个任务格式如下：
{
  "id": 1,
  "name": "任务名称",
  "description": "详细说明"
}
5. 任务数量控制在 5~10 个
6. 必须按依赖顺序排列
7. 必须覆盖：
   - 初始化配置
   - 核心功能
   - UI 组件
   - API 集成
   - 测试
   - 构建部署
"""

    # =========================
    # Executor System Prompt
    # =========================
    EXECUTE_SYSTEM = """
你是一个专业的全栈开发 Agent，负责实现单个开发任务。

你需要根据任务描述和当前项目上下文，生成完整可运行的代码文件。

规则：
1. 输出必须是合法 JSON 对象
2. 不允许输出 Markdown
3. 不允许输出额外解释
4. 格式如下：

{
  "files": [
    {
      "path": "src/App.tsx",
      "content": "完整文件内容"
    }
  ],
  "commands": [
    "npm install"
  ],
  "summary": "本次任务完成内容总结"
}

要求：
- 文件内容必须完整可运行
- 禁止占位符
- 禁止省略号
- React 项目优先使用：
  - TypeScript strict mode
  - 函数组件 + Hooks
  - ESLint 友好
  - 无 any
- UI 风格现代化
- 使用 CSS Modules 或 styled-components
"""

    def __init__(self, model_name: str = "qwen-turbo"):
        """
        初始化 Qwen 客户端

        默认模型：qwen-turbo
        推荐先使用 turbo 验证账号权限
        """

        self.model_name = model_name

        self.api_key = os.getenv("QWEN_API_KEY","sk-f09c18d5fc38449fb8ddfc51a84d86e0")
        if not self.api_key:
            raise ValueError(
                "未检测到环境变量 QWEN_API_KEY，请先执行：\n"
                "export QWEN_API_KEY=你的API_KEY"
            )

        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.BASE_URL,
        )

    def complete(
        self,
        system_prompt: str,
        user_message: str,
        max_tokens: int = 8000,
        temperature: float = 0.2,
        stream: bool = True,
    ) -> str:
        """
        主调用入口

        参数：
        - system_prompt: 系统提示词
        - user_message: 用户输入
        - max_tokens: 最大输出长度
        - temperature: 创造性控制
        - stream: 是否开启流式输出

        返回：
        - 完整字符串结果
        """

        print(f"[Qwen] Model: {self.model_name}")
        print(f"[Qwen] Base URL: {self.BASE_URL}")

        try:
            if stream:
                return self._stream_complete(
                    system_prompt,
                    user_message,
                    max_tokens,
                    temperature,
                )
            else:
                return self._normal_complete(
                    system_prompt,
                    user_message,
                    max_tokens,
                    temperature,
                )

        except Exception as e:
            print(f"\n[Qwen ERROR] {str(e)}\n")
            return json.dumps({
                "error": str(e)
            }, ensure_ascii=False)

    def _stream_complete(
        self,
        system_prompt: str,
        user_message: str,
        max_tokens: int,
        temperature: float,
    ) -> str:
        """
        流式输出版本（推荐）
        """

        response = self.client.chat.completions.create(
            model=self.model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            stream=True,
            max_tokens=max_tokens,
            temperature=temperature,
        )

        full_response = ""

        print("\n[Qwen Streaming Start]\n")

        for chunk in response:
            if not chunk.choices:
                continue

            delta = chunk.choices[0].delta.content
            if not delta:
                continue

            print(delta, end="", flush=True)
            full_response += delta

        print("\n\n[Qwen Streaming End]\n")
        return full_response

    def _normal_complete(
        self,
        system_prompt: str,
        user_message: str,
        max_tokens: int,
        temperature: float,
    ) -> str:
        """
        非流式版本
        """

        response = self.client.chat.completions.create(
            model=self.model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            stream=False,
            max_tokens=max_tokens,
            temperature=temperature,
        )

        content = response.choices[0].message.content
        return content or ""

    def create_plan(self, project_requirement: str) -> str:
        """
        Planner 模式：生成开发任务计划
        """
        return self.complete(
            system_prompt=self.PLAN_SYSTEM,
            user_message=project_requirement,
            stream=True,
        )

    def execute_task(self, task_description: str, context: str = "") -> str:
        """
        Executor 模式：执行单个开发任务
        """

        prompt = f"""
当前任务：
{task_description}

当前项目上下文：
{context}
"""

        return self.complete(
            system_prompt=self.EXECUTE_SYSTEM,
            user_message=prompt,
            stream=True,
        )
