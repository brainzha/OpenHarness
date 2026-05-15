# main.py

import argparse
from typing import Any, Dict, Optional

from agent.agent import HarnessAgent
from agent.repair_agent import RepairAgent

from model.qwen import QwenModel
from sandbox.sandbox import Sandbox
from memory.store import MemoryStore
from harness.loader import ConfigLoader

from agent.resume import (
    ResumeManager,
    FileRegistry,
    DiffEngine,
    RestoreEngine,
    AgentStatus,
)


GOAL_PATH = "./goals/goal.md"
REPAIR_PATH = "./goals/repair.md"

AGENTS_MD_PATH = "config/agents.md"
RULES_PATH = "config/rules.json"

WORKSPACE = "./webapp"
REGISTRY_PATH = "runtime/file_registry.json"
MEMORY_PATH = "memory/store.json"

MODEL_NAME = "qwen3.6-plus-2026-04-02"


def load_text(path: str, required: bool = True) -> str:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        if required:
            raise
        return ""


def build_config() -> Dict[str, Any]:
    return ConfigLoader(
        AGENTS_MD_PATH,
        RULES_PATH,
    ).load()


def build_components():
    model = QwenModel(
        model_name=MODEL_NAME,
    )

    sandbox = Sandbox(False)

    memory = MemoryStore(
        MEMORY_PATH,
    )

    registry = FileRegistry(
        registry_path=REGISTRY_PATH,
        workspace=WORKSPACE,
    )

    diff_engine = DiffEngine(
        registry,
        workspace=WORKSPACE,
    )

    restore_engine = RestoreEngine(
        registry,
    )

    return model, sandbox, memory, registry, diff_engine, restore_engine


def initialize_resume(goal: str) -> ResumeManager:
    resume_manager = ResumeManager(
        goal=goal,
    )
    print(f"[Main]initialize_resume")
    decision = resume_manager.initialize()

    print(f"[Main] resume decision = {decision.mode}")

    return resume_manager


def bootstrap_registry_if_needed(
    registry: FileRegistry,
    resume_manager: ResumeManager,
) -> None:
    if not registry.is_empty():
        return

    print("[Main] bootstrap registry from workspace")

    registry.bootstrap_from_workspace()

    if resume_manager.state:
        resume_manager.state.current_step = 0
        resume_manager.state.status = AgentStatus.RUNNING

    print("[Main] registry bootstrap completed")


def detect_corrupted_step(
    registry: FileRegistry,
    diff_engine: DiffEngine,
) -> Optional[int]:
    for step in registry.get_all_steps():
        diff = diff_engine.diff_step(step)

        if (
            diff.get("missing")
            or diff.get("modified")
            or diff.get("extra")
        ):
            print(f"[Main] corruption detected at step={step}")
            print(
                "[Main] diff: "
                f"missing={len(diff.get('missing', []))}, "
                f"modified={len(diff.get('modified', []))}, "
                f"extra={len(diff.get('extra', []))}"
            )
            return step

    return None


def recover_if_corrupted(
    registry: FileRegistry,
    diff_engine: DiffEngine,
    restore_engine: RestoreEngine,
    resume_manager: ResumeManager,
) -> None:
    corrupted_step = detect_corrupted_step(
        registry=registry,
        diff_engine=diff_engine,
    )

    if corrupted_step is None:
        print("[Main] file registry verified")
        return

    latest_valid_step = registry.get_latest_valid_step()

    print(f"[Main] rollback target step={latest_valid_step}")

    diff = diff_engine.diff_step(latest_valid_step)

    restore_engine.recover(
        latest_valid_step,
        diff,
    )

    registry.clear_after_step(corrupted_step)

    if resume_manager.state:
        resume_manager.state.current_step = latest_valid_step
        resume_manager.state.status = AgentStatus.REPAIR

    resume_manager.save()

    print("[Main] restore completed")


def run_normal_flow(
    goal: str,
    config: Dict[str, Any],
    model,
    sandbox,
    memory,
    resume_manager: ResumeManager,
    registry: FileRegistry,
) -> Dict[str, Any]:
    agent = HarnessAgent(
        model=model,
        config=config,
        sandbox=sandbox,
        memory=memory,
        resume_manager=resume_manager,
        file_registry=registry,
        workspace_root=WORKSPACE,
    )

    print(f"[Main] run mode: HarnessAgent.run()")

    return agent.run(
        goal=goal,
    )


def run_repair_flow(
    goal: str,
    repair_request: str,
    config: Dict[str, Any],
    model,
    sandbox,
    resume_manager: ResumeManager,
    registry: FileRegistry,
) -> Dict[str, Any]:
    if resume_manager.state is None:
        raise RuntimeError("Repair mode requires existing resume state")

    repair_agent = RepairAgent(
        model=model,
        agents_md=config.get("agents", ""),
    )

    print("[Main] repair mode: RepairAgent.run_user_repair()")

    result = repair_agent.run_user_repair(
        goal=goal,
        repair_request=repair_request,
        state=resume_manager.state,
        sandbox=sandbox,
        workspace_root=WORKSPACE,
        file_registry=registry,
    )

    state = resume_manager.state

    state.success = bool(result.get("success"))
    state.last_output = result
    state.last_error = result.get("error")
    state.status = (
        AgentStatus.COMPLETED
        if state.success
        else AgentStatus.FAILED
    )

    resume_manager.save()

    return result


def main(mode: str = "run") -> None:
    print("[BOOT] Starting OpenHarness Runtime...")
    print(f"[Main] mode = {mode}")

    goal = load_text(GOAL_PATH)

    config = build_config()

    resume_manager = initialize_resume(goal)
    print("f[Main] resume manager init done")
    (
        model,
        sandbox,
        memory,
        registry,
        diff_engine,
        restore_engine,
    ) = build_components()
    print("f[Main] build_components done")
    bootstrap_registry_if_needed(
        registry=registry,
        resume_manager=resume_manager,
    )
    print("f[Main] bootstrap_registry_if_needed done")
    recover_if_corrupted(
        registry=registry,
        diff_engine=diff_engine,
        restore_engine=restore_engine,
        resume_manager=resume_manager,
    )
    print("f[Main] recover_if_corrupted done")
    if mode == "run":
        result = run_normal_flow(
            goal=goal,
            config=config,
            model=model,
            sandbox=sandbox,
            memory=memory,
            resume_manager=resume_manager,
            registry=registry,
        )

    elif mode == "repair":
        repair_request = load_text(
            REPAIR_PATH,
            required=False,
        )

        if not repair_request.strip():
            raise RuntimeError(
                f"Repair mode requires {REPAIR_PATH}"
            )

        result = run_repair_flow(
            goal=goal,
            repair_request=repair_request,
            config=config,
            model=model,
            sandbox=sandbox,
            resume_manager=resume_manager,
            registry=registry,
        )

    else:
        raise ValueError(f"Unknown mode: {mode}")

    print("\n[RESULT]")
    
    print(f"success = {result.get('success')}")
    if result.get("error"):
        print(f"error   = {result.get('error')}")


def parse_args():
    parser = argparse.ArgumentParser(
        description="OpenHarness Runtime",
    )

    parser.add_argument(
        "--mode",
        default="run",
        choices=["run", "repair"],
        help="运行模式：run 或 repair",
    )

    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    main(mode=args.mode)