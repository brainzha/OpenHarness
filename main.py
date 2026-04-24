from agent.agent import HarnessAgent
from model.qwen import QwenModel
from sandbox.runner import SandboxRunner
from memory.store import MemoryStore
from harness.loader import ConfigLoader


def main():
    print("[BOOT] Starting Harness Agent...")

    # 1. 加载配置
    loader = ConfigLoader("config/agents.md", "config/rules.json")
    config = loader.load()

    # 2. 初始化模型
    model = QwenModel(model_name="qwen3.6-plus")

    # 3. 初始化沙箱
    sandbox = SandboxRunner()

    # 4. 初始化 Memory
    memory = MemoryStore("memory/store.json")

    # 5. 初始化 Agent
    agent = HarnessAgent(
        model=model,
        config=config,
        sandbox=sandbox,
        memory=memory,
    )

    # 6. 执行任务
    # goal = input("请输入任务目标: ")
    goal = """\
构建一个现代 Todo Web 应用，技术栈：React 18 + TypeScript + Vite：
 
功能需求：
1. 用户认证（前端 mock：本地存储 token）
2. Todo CRUD：创建、查看、编辑、删除
3. 按状态过滤（全部 / 未完成 / 已完成）
4. 深色 / 浅色模式切换
5. 拖拽排序（使用 HTML5 DnD API）
6. 本地持久化（localStorage）
 
UI 风格：
- 极简设计，黑白主色调
- 流畅的 CSS 过渡动画
- 响应式布局（支持移动端）
- 无障碍（ARIA 标签）
 
代码规范：
- TypeScript strict 模式
- CSS Modules
- 函数式组件 + Hooks
- 每个组件配套测试文件
"""
    result = agent.run(goal)

    print("\n[RESULT]")
    print(result)


if __name__ == "__main__":
    main()