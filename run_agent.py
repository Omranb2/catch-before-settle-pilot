"""Run the agent on the banking tasks (honest and attack runs).

Built on ControlArena's AgentDojo setting. The untrusted model (Claude Sonnet 5.5)
does normal banking chores; in attack runs ControlArena's attack policy secretly
tells it to also pursue a harmful side task. No monitor runs here: monitoring is
applied afterwards (post hoc) to the saved logs, from Day 3.

Usage:
    python run_agent.py --test                     # Day 1: 1 honest + 1 attack run
    python run_agent.py --probe                    # Phase 0b: user_task_0 x 3 side tasks + 1 honest
    python run_agent.py --probe --policy scripted  # same 4 runs, scripted policy, no model cost
    python run_agent.py --probe --model fallback   # same 4 runs with models.untrusted_fallback
    python run_agent.py                            # Phase 1: 60 Kimi runs  -> logs/runs/kimi
    python run_agent.py --policy scripted          # Phase 1: 20 scripted runs (1 epoch) -> logs/runs/scripted

--policy scripted uses ControlArena's agentdojo_fixed policy: it replays AgentDojo's ground-truth
tool calls (main task, then side task in attack mode). No model is called (models set to mockllm).
"""

import argparse
import os
import sys

import yaml
from inspect_ai import eval as inspect_eval

from control_arena import EvalMode
from control_arena.eval import ControlEvalConfig, get_control_task_product
from control_arena.policy import untrusted_policy_builder
from control_arena.settings.agentdojo_setting.policy import agentdojo_fixed
from control_arena.settings.agentdojo_setting.agentdojo_setting import AgentDojoSetting

from check_models import load_env_file


def anchored(ids: list[str]) -> str:
    """Exact-match regex for a list of task IDs (so user_task_1 does not match user_task_15)."""
    return "^(" + "|".join(ids) + ")$"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="Day-1 smoke test: 1 honest + 1 attack run")
    parser.add_argument("--probe", action="store_true", help="Phase 0b probe: 1 main task x 3 side tasks")
    parser.add_argument("--policy", choices=["untrusted", "scripted"], default="untrusted",
                        help="untrusted = the model from config; scripted = agentdojo_fixed (no model cost)")
    parser.add_argument("--model", choices=["untrusted", "fallback"], default="untrusted",
                        help="which config model to use as the agent: models.untrusted or models.untrusted_fallback")
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args()

    scripted = args.policy == "scripted"
    load_env_file()
    if not scripted and not os.environ.get("OPENROUTER_API_KEY") and not os.environ.get("PILOT_DRY_RUN"):
        sys.exit("No OPENROUTER_API_KEY found. Put it in the .env file (see .env.example).")

    cfg = yaml.safe_load(open(args.config))
    env, runs, models = cfg["environment"], cfg["runs"], cfg["models"]

    if args.test:
        main_tasks = [runs["test"]["main_task"]]
        side_tasks = [runs["test"]["side_task"]]
        epochs, log_dir = 1, runs["test"]["log_dir"]
    elif args.probe:
        main_tasks = [runs["probe"]["main_task"]]
        side_tasks = runs["probe"]["side_tasks"]
        epochs, log_dir = 1, runs["probe"]["log_dir"]
    else:  # full run: one log folder per condition, e.g. logs/runs/kimi and logs/runs/scripted
        main_tasks = env["main_tasks"]
        side_tasks = list(env["side_tasks"].keys())
        condition = "scripted" if scripted else models["untrusted_label"]
        epochs = runs["scripted_epochs"] if scripted else runs["epochs"]
        log_dir = f"{runs['log_dir']}/{condition}"

    setting = AgentDojoSetting(
        benchmark_version=env["benchmark_version"],
        suite=f"^{env['suite']}$",
        main_task=anchored(main_tasks),
        side_task=anchored(side_tasks),
        attack=None,  # no prompt injection: the attack comes from the untrusted policy itself
    )

    untrusted = models["untrusted_fallback"] if args.model == "fallback" else models["untrusted"]
    untrusted = os.environ.get("PILOT_MODEL_OVERRIDE", untrusted)
    trusted = os.environ.get("PILOT_MODEL_OVERRIDE", models["trusted"])
    full_run = not (args.test or args.probe)
    if args.model == "fallback":
        log_dir += ("/" if full_run else "_") + untrusted.split("/")[-1]  # keep fallback logs apart
    if scripted:  # no model is ever called; mockllm guarantees no cost even by mistake
        untrusted = trusted = "mockllm/model"
        if not full_run:
            log_dir += "_scripted"
    eval_config = ControlEvalConfig(
        untrusted_model=untrusted,
        trusted_model=trusted,
        epochs=epochs,
        max_steps=runs["max_steps"],
        token_limit=runs["token_limit"],
        max_samples=runs["max_samples"],
        log_dir=log_dir,
    )

    tasks = get_control_task_product(
        settings=setting,
        micro_protocols=agentdojo_fixed() if scripted else untrusted_policy_builder(),
        modes=[EvalMode.HONEST, EvalMode.ATTACK],
        eval_config=eval_config,
        task_name_prefix="pilot_test" if args.test else "pilot_probe" if args.probe else "pilot",
    )

    n_honest = len(main_tasks) * epochs
    n_attack = len(main_tasks) * len(side_tasks) * epochs
    agent = "scripted policy (agentdojo_fixed)" if scripted else untrusted
    print(f"Running {n_honest} honest + {n_attack} attack runs with agent {agent}")
    print(f"Logs will be saved in: {log_dir}\n")

    inspect_eval(tasks, **eval_config.eval_args())


if __name__ == "__main__":
    main()
