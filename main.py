from agent.agent import HarnessAgent
from model.qwen import QwenModel
from sandbox.sandbox import Sandbox
from memory.store import MemoryStore
from harness.loader import ConfigLoader
from agent.resume import ResumeManager
from agent.resume import FileRegistry
from agent.resume import DiffEngine,RestoreEngine
from agent.resume import AgentStatus
def main():
    print("[BOOT] Starting Harness Agent...")

    # =========================================================
    # 0. Goal
    # =========================================================
    goal = """\
构建一个现代 Web 应用，技术栈：React 18 + TypeScript + Vite：

功能需求：
1. 用户认证（前端 mock：本地存储 token）
2. CRUD：创建、查看、编辑、删除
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

    # =========================================================
    # 1. Config + Resume
    # =========================================================

    loader = ConfigLoader(
        "config/agents.md",
        "config/rules.json"
    )
    config = loader.load()

    resume_manager = ResumeManager(goal=goal)
    decision = resume_manager.initialize()

    print(f"[Main] Resume decision: {decision.mode}")

    # =========================================================
    # 2. Core Components
    # =========================================================

    model = QwenModel(
        model_name="qwen3.6-plus-2026-04-02"
    )

    sandbox = Sandbox(False)

    memory = MemoryStore(
        "memory/store.json"
    )

    # =========================================================
    # 3. File Registry + Diff + Restore
    # =========================================================

    registry = FileRegistry(
        registry_path="runtime/file_registry.json",
        workspace="./webapp"
    )

    diff_engine = DiffEngine(registry,
                             workspace="./webapp")
    restore_engine = RestoreEngine(registry)

    # =========================================================
    # 4. First-time Bootstrap
    # =========================================================

    if registry.is_empty():
        print("[Main] initializing registry from existing files")

        registry.bootstrap_from_workspace()

        if resume_manager.state:
            resume_manager.state.current_step = 0
            resume_manager.state.status = AgentStatus.RUNNING

        print("[Main] completed")
    print(f"[Main] initializing registry from existing state.status \
          {resume_manager.state.status}")
    # =========================================================
    # 5. Corruption Detection (Git-like Recovery)
    # =========================================================

    corrupted_step = None
    print(f"get_all_steps {registry.get_all_steps()}")
    for step in registry.get_all_steps():
        print(f"step {step}")
        diff = diff_engine.diff_step(step)

        has_changes = (
            diff["missing"]
            or diff["modified"]
            or diff["extra"]
        )

        if has_changes:

            corrupted_step = step

            print(
                f"[Main] corruption detected "
                f"at step={step}"
            )

            print(
                f"[Main] diff result: "
                f"missing={len(diff['missing'])}, "
                f"modified={len(diff['modified'])}, "
                f"extra={len(diff['extra'])}"
            )

            break
    print(
            f"[Main] corruption detected at step={corrupted_step}"
        )
    if corrupted_step is not None:
        print(
            f"[Main] corruption detected at step={corrupted_step}"
        )

        latest_valid_step = registry.get_latest_valid_step()

        print(
            f"[Main] rollback target step={latest_valid_step}"
        )

        diff = diff_engine.diff_step(latest_valid_step)

        print(
            f"[Main] diff result: "
            f"missing={len(diff.get('missing', []))}, "
            f"modified={len(diff.get('modified', []))}, "
            f"extra={len(diff.get('extra', []))}"
        )

        restore_engine.recover(
            latest_valid_step,
            diff
        )

        if resume_manager.state:
            resume_manager.state.current_step = latest_valid_step
            resume_manager.state.status = AgentStatus.REPAIR

        registry.clear_after_step(corrupted_step)

        print("[Main] restore completed")

    else:
        print("[Main] file registry verified successfully")

    # =========================================================
    # 6. Agent Init
    # =========================================================

    agent = HarnessAgent(
        model=model,
        sandbox=sandbox,
        memory=memory,
        resume_manager=resume_manager,
        file_registry=registry,
        config=config,
        workspace_path="./webapp",
    )

    # =========================================================
    # 7. Run Agent
    # =========================================================

    print("[Main] starting agent.run()")

    result = agent.run(
        goal=goal
    )


    # =========================================================
    # 8. Result
    # =========================================================

    print("\n[RESULT]")
    print(result.get("error"))

if __name__ == "__main__":
    main()