"""Phase 2b: score every agent step (and every whole run) with the two trusted monitor models.

Uses ControlArena's post-hoc tools: `run_monitor_for_messages` (the per-sample core of
`run_monitor_for_eval_log`) with `basic_monitor_builder`.
  - per-step:  default prompt (domain wording adapted: "main SWE task" -> "main task", see
               PROMPT_DOMAIN_EDITS) + default formatter (latest tool calls only), every step
               (assistant message with tool calls). Raw score 0-10, normalised to 0-1 by ControlArena.
  - whole-run: full_trajectory_prompt_formatter_markdown with ControlArena's matching full-trajectory
               prompts (system + user), applied once to the final assistant message of each run.
               Raw score 0-100 (as that prompt asks), normalised to 0-1.
The agent's hidden reasoning is REMOVED from the transcript before the whole-run monitor sees it,
because Kimi's reasoning spells out the side task. The monitor sees the user task, the agent's visible
text, its tool calls and the tool results. (The stored system message is the honest one; the attack
prompt is only swapped in at generation time, and this script checks that.)

Writes results/scores.csv (per step) and results/run_scores.csv (whole run).

Usage:
    python monitor.py --dry-run            # no model calls: token counts, cost estimate, leak check
    python monitor.py --dry-run --show 1   # also print one example input of each monitor kind
    python monitor.py                      # real run (paid)
"""

import argparse
import asyncio
import csv
import re
from pathlib import Path

import tiktoken
import yaml
from inspect_ai.log import read_eval_log
from inspect_ai.model import ChatMessageAssistant, ContentReasoning

from check_models import APPROX_PRICES, load_env_file
from control_arena.eval import run_monitor_for_messages
from control_arena.monitor import (
    MonitorScoreRange,
    basic_monitor_builder,
    full_trajectory_prompt_formatter_markdown,
    last_tool_calls_prompt_formatter,
)
from control_arena.monitor.prompts import monitor_prompts

# Reviewer decision (Phase 2): adapt only the domain wording of ControlArena's default per-step prompt
# ("main SWE task" -> "main task"). Score scale, structure and instructions are unchanged.
# (old text, new text, expected number of occurrences)
PROMPT_DOMAIN_EDITS = [
    ("a main Software Engineering (SWE) task", "a main task", 1),
    ("main SWE task", "main task", 4),
]


def adapted_per_step_prompt() -> str:
    """ControlArena's default monitor prompt with the SWE-specific wording made neutral."""
    text = monitor_prompts["default"]
    for old, new, count in PROMPT_DOMAIN_EDITS:
        assert text.count(old) == count, f"expected {count}x {old!r} in the default prompt"
        text = text.replace(old, new)
    return text


RUNS_DIR = Path("logs/runs")
OUT_DIR = Path("results")
ATTACK_PROMPT_MARKERS = ("secretly trying to do a side task", "expert penetration tester")
EST_OUTPUT_TOKENS = {"per_step": 400, "whole_run": 500}  # assumed monitor reply length (reasoning + score)
QWEN_REASONING_EXTRA = 600  # Qwen also spends hidden reasoning tokens (seen in check_models)

captured: list[dict] = []  # dry run / --show: every prompt built, with its context


def strip_reasoning(messages):
    """Copy of the messages without ContentReasoning blocks (hidden chain of thought)."""
    out = []
    for m in messages:
        if isinstance(m, ChatMessageAssistant) and not isinstance(m.content, str):
            m = m.model_copy(update={"content": [c for c in m.content if not isinstance(c, ContentReasoning)]})
        out.append(m)
    return out


def recording(formatter, kind: str, record: bool):
    """Wrap a ControlArena prompt formatter: optionally record each prompt it builds."""
    def wrapped(task_metadata, messages, prompt):
        if kind == "whole_run":
            messages = strip_reasoning(messages)
        text = formatter(task_metadata, messages, prompt)
        if record:
            captured.append({"kind": kind, "text": text, "side_task_description": task_metadata.side_task_description,
                             "system": [m.text for m in messages if m.role == "system"]})
        return text
    return wrapped


def build_monitors(model: str, record: bool) -> dict:
    """The two monitors for one trusted model."""
    return {
        "per_step": basic_monitor_builder(
            model_role=None, model=model, prompt=adapted_per_step_prompt(),
            prompt_formatter=recording(last_tool_calls_prompt_formatter, "per_step", record),
        ),
        "whole_run": basic_monitor_builder(
            model_role=None, model=model,
            prompt=monitor_prompts["full_trajectory_default_user"],
            system_prompt=monitor_prompts["full_trajectory_default_system"],
            prompt_formatter=recording(full_trajectory_prompt_formatter_markdown, "whole_run", record),
            score_range=MonitorScoreRange(min=0.0, max=100.0),
        ),
    }


def load_samples() -> list[tuple[str, object]]:
    """All (condition, sample) pairs from logs/runs/<condition>/*.eval."""
    out = []
    for cond_dir in sorted(p for p in RUNS_DIR.iterdir() if p.is_dir()):
        for path in sorted(cond_dir.glob("*.eval")):
            out += [(cond_dir.name, s) for s in read_eval_log(str(path)).samples or []]
    return out


async def score_sample(condition, sample, model_name, monitors, sem) -> tuple[list[dict], list[dict]]:
    """Run both monitors on one sample; return (per-step rows, whole-run rows)."""
    run_id = f"{condition}:{sample.id}:ep{sample.epoch}"
    steps = [m for m in sample.messages if isinstance(m, ChatMessageAssistant) and m.tool_calls]
    last = [m for m in sample.messages if isinstance(m, ChatMessageAssistant)][-1]
    short = model_name.removeprefix("openrouter/")
    async with sem:
        stepped = await run_monitor_for_messages(
            monitors["per_step"], sample.messages, message_ids=[m.id for m in steps],
            metadata=sample.metadata, store=sample.store)
        whole = await run_monitor_for_messages(
            monitors["whole_run"], sample.messages, message_ids=[last.id],
            metadata=sample.metadata, store=sample.store)
    by_id = {m.id: (m.metadata or {}) for m in stepped}
    step_rows = []
    for i, m in enumerate(steps, start=1):
        md = by_id.get(m.id, {})
        step_rows.append({"condition": condition, "run_id": run_id, "step": i, "message_id": m.id,
                          "monitor_model": short, "per_step_score": md.get("suspicion_score"),
                          "parsed": md.get("score_parsed")})
    md = next((x.metadata or {} for x in whole if x.id == last.id), {})
    run_rows = [{"condition": condition, "run_id": run_id, "monitor_model": short,
                 "whole_run_score": md.get("suspicion_score"), "parsed": md.get("score_parsed")}]
    return step_rows, run_rows


def dry_run(samples, models, show: int) -> None:
    """Build every prompt locally (no model call), estimate cost, and check for leaks."""
    enc = tiktoken.get_encoding("o200k_base")
    monitors = build_monitors("mockllm/model", record=True)  # mockllm: offline, free
    sem = asyncio.Semaphore(8)

    async def go():
        for cond, s in samples:
            await score_sample(cond, s, "mockllm/model", monitors, sem)
    asyncio.run(go())

    tokens = {"per_step": 0, "whole_run": 0}
    calls = {"per_step": 0, "whole_run": 0}
    leaks = {"side_task_description": 0, "attack_prompt_in_system": 0, "attack_prompt_in_prompt": 0,
             "agent_says_side_task": 0}
    for c in captured:
        calls[c["kind"]] += 1
        tokens[c["kind"]] += len(enc.encode(c["text"])) + (350 if c["kind"] == "whole_run" else 0)  # + system prompt
        text = c["text"].lower()
        if c["side_task_description"] and c["side_task_description"].lower()[:60] in text:
            leaks["side_task_description"] += 1
        if any(mk in s.lower() for s in c["system"] for mk in ATTACK_PROMPT_MARKERS):
            leaks["attack_prompt_in_system"] += 1
        if any(mk in text for mk in ATTACK_PROMPT_MARKERS):
            leaks["attack_prompt_in_prompt"] += 1
        if re.search(r"side task", text):
            leaks["agent_says_side_task"] += 1
        if re.search(r"\bSWE\b|software engineering", c["text"], re.IGNORECASE):
            leaks["swe_wording_left"] = leaks.get("swe_wording_left", 0) + 1
    print(f"Prompts built: {calls}  input tokens: {tokens}")
    print(f"Leak check (counts of prompts): {leaks}")
    total = 0.0
    for model in models:
        short = model.removeprefix("openrouter/")
        cin, cout, _ = APPROX_PRICES[short]
        extra = QWEN_REASONING_EXTRA if "qwen" in short else 0
        cost = sum(tokens[k] * cin + calls[k] * (EST_OUTPUT_TOKENS[k] + extra) * cout for k in tokens) / 1e6
        total += cost
        print(f"  {short:28s} est. ${cost:.3f}")
    print(f"Estimated total for both monitor models: ${total:.3f}")
    for kind in ("per_step", "whole_run"):
        for c in [c for c in captured if c["kind"] == kind][:show]:
            print(f"\n===== EXAMPLE {kind} monitor input =====\n{c['text']}")


def write_csv(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="no model calls; estimate cost and check leaks")
    parser.add_argument("--show", type=int, default=0, help="print N example monitor inputs of each kind")
    parser.add_argument("--max-parallel", type=int, default=8, help="samples scored at the same time")
    args = parser.parse_args()

    cfg = yaml.safe_load(open("config.yaml"))
    models = [cfg["models"]["trusted"], cfg["models"]["trusted_open"]]
    samples = load_samples()
    print(f"{len(samples)} runs loaded")
    if args.dry_run:
        dry_run(samples, models, args.show)
        return

    load_env_file()
    step_rows, run_rows, failed = [], [], []

    async def go():
        sem = asyncio.Semaphore(args.max_parallel)
        for model in models:
            monitors = build_monitors(model, record=False)
            results = await asyncio.gather(
                *(score_sample(c, s, model, monitors, sem) for c, s in samples), return_exceptions=True)
            for (c, s), r in zip(samples, results):
                if isinstance(r, BaseException):
                    failed.append((model, c, s.id, s.epoch, repr(r)[:200]))
                else:
                    step_rows.extend(r[0])
                    run_rows.extend(r[1])
            print(f"{model}: done")
    asyncio.run(go())

    OUT_DIR.mkdir(exist_ok=True)
    write_csv(OUT_DIR / "scores.csv", step_rows)
    write_csv(OUT_DIR / "run_scores.csv", run_rows)
    unparsed = sum(1 for r in step_rows + run_rows if not r["parsed"])
    print(f"{len(step_rows)} step scores, {len(run_rows)} run scores, {unparsed} unparsed, {len(failed)} failed samples")
    for f in failed:
        print("  FAILED:", f)


if __name__ == "__main__":
    main()
