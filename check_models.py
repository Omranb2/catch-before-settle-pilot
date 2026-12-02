"""Day 1 - Step 1: check that your OpenRouter key and the 3 model IDs work.

Sends one tiny message to each model and prints the reply, the tokens used
and an approximate cost. Total cost: well under $0.01.

Usage:
    python check_models.py
"""

import asyncio
import os
import sys

import yaml
from inspect_ai.model import GenerateConfig, get_model

# OpenRouter list prices in $ per million tokens (input, output, cache read), checked 2026-12-02.
# For cost estimates only; the OpenRouter dashboard has the exact spend.
APPROX_PRICES = {
    "anthropic/claude-sonnet-5.5": (2.00, 10.00, 0.10),
    "moonshotai/kimi-k2.6": (0.65, 3.41, 0.15),
    "deepseek/deepseek-v4-flash": (0.12, 0.17, 0.024),
    "anthropic/claude-haiku-5.5": (0.10, 0.50, 0.01),
    "qwen/qwen3.6-35b-a3b": (0.12, 0.90, 0.108),
}


def load_env_file(path: str = ".env") -> None:
    """Read OPENROUTER_API_KEY from a local .env file if it is not already set."""
    if os.environ.get("OPENROUTER_API_KEY") or not os.path.exists(path):
        return
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


async def check(model_name: str) -> bool:
    short = model_name.removeprefix("openrouter/")
    print(f"\n--- {short}")
    try:
        # 1000, not 20: Qwen's hidden reasoning used up 20 tokens and returned an empty reply
        model = get_model(model_name, config=GenerateConfig(max_tokens=1000))
        out = await model.generate("Reply with exactly the word: OK")
    except Exception as e:  # show the error plainly so it can be sent to Claude
        print(f"  FAILED: {type(e).__name__}: {e}")
        return False
    usage = out.usage
    print(f"  reply : {out.completion.strip()!r}")
    if not out.completion.strip():
        print("  WARNING: empty visible reply")
    if usage:
        cin, cout, _ = APPROX_PRICES.get(short, (0, 0, 0))
        cost = usage.input_tokens / 1e6 * cin + usage.output_tokens / 1e6 * cout
        print(f"  tokens: {usage.input_tokens} in / {usage.output_tokens} out  (~${cost:.6f})")
    return True


async def main() -> None:
    load_env_file()
    if not os.environ.get("OPENROUTER_API_KEY"):
        sys.exit("No OPENROUTER_API_KEY found. Put it in the .env file (see .env.example).")
    cfg = yaml.safe_load(open("config.yaml"))
    names = [cfg["models"][k] for k in ("untrusted", "untrusted_fallback", "trusted", "trusted_open")]
    results = [await check(n) for n in names]
    ok_msg = f"all {len(names)} models work"
    print("\nRESULT:", ok_msg if all(results) else "some models failed - send this output to Claude")


if __name__ == "__main__":
    asyncio.run(main())
