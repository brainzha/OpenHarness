from agent.agent import HarnessAgent
from model.qwen import QwenModel
from sandbox.sandbox import Sandbox
from memory.store import MemoryStore
from harness.loader import ConfigLoader
from agent.resume import ResumeManager
from agent.resume import FileRegistry
from agent.resume import DiffEngine,RestoreEngine
from agent.resume import AgentStatus

def load_goal(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()
    
    
def main():
    print("[BOOT] Starting Harness Agent...")

    # =========================================================
    # 0. Goal
    # =========================================================
    goal = load_goal(
        "./goals/goal.md"
    )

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