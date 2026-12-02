# Catch it before it settles: a feasibility pilot

When an AI agent with payment permissions secretly causes financial harm, how much of that harm becomes permanent
before a monitor catches it? This pilot runs a Kimi K2.6 agent on ControlArena's AgentDojo banking tasks (60 runs, plus a
scripted-attacker baseline), scores every step and every run with trusted monitors (Claude Haiku 5.5, Qwen 3.6), and
simulates when each harmful payment becomes final under synchronous, semi-synchronous and asynchronous monitoring.
With 1-hour settlement and 1-hour review delay, 4.8% / 7.1% / 40.5% of successful attacks ended in permanent harm.
Asynchronous review was too late for every run containing an immediate transfer and in time for every run that used
only delayed payments.

**Read the 1-page note: [PILOT_NOTE.md](PILOT_NOTE.md).**

![Harm made permanent before detection](results/figure.png)

## How to reproduce

**Setup** (tested on Windows 11 with Python 3.14; any Python ≥ 3.11 should work):
```bash
python -m venv .venv
.venv/Scripts/activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt   # pinned: control-arena 20.1.1, inspect-ai 0.3.294, agentdojo 0.1.33
cp .env.example .env              # then paste your OpenRouter key after OPENROUTER_API_KEY=
```
All models are called through OpenRouter (`config.yaml` holds every setting). If HTTPS is intercepted on your machine
(e.g. antivirus web scanning), add `SSL_CERT_FILE=` / `REQUESTS_CA_BUNDLE=` lines to `.env` that point to a CA bundle
that includes the interceptor's root certificate.

**Commands per phase** (each phase has a report in `reports/`):

| Phase | Command | API cost (pilot) |
|---|---|---|
| 0 setup and smoke test | `python check_models.py` · `python run_agent.py --test` · `python inspect_logs.py logs/test` | < $0.05 |
| 0b attacker probe | `python run_agent.py --probe` (Kimi) · `--probe --model fallback` (DeepSeek) · `--probe --policy scripted` (free) | ≈ $0.09 |
| 1 full runs | `python run_agent.py` (60 Kimi runs → `logs/runs/kimi`) · `python run_agent.py --policy scripted` (20 runs, free) · `python inspect_logs.py logs/runs/kimi --summary` | $1.84 |
| 2 steps and monitors | `python extract.py` · `python monitor.py --dry-run` (free cost estimate and leak check) · `python monitor.py` · `python summarize_scores.py` | $0.76 |
| 3 timing and figures | `python timing.py` · `python figure.py` | $0 |

Model outputs vary between runs, so a rerun gives similar but not identical numbers. Phases 2 and 3 are fully
reproducible from the logs. `logs/` is not in the repository because it is large; everything derived from it is in `results/`.

## Results files (`results/`)
| File | Contents |
|---|---|
| `figure.png` | Main figure: % of successful attacks with permanent harm vs settlement delay D (Kimi attacker, Haiku monitor) |
| `figure_qwen.png`, `figure_scripted.png` | Same figure for the Qwen monitor (secondary) and the scripted attacker |
| `headline.txt` | Headline sentence with and without the 5 runs where the agent disclosed its side task |
| `timing_table.csv` | Every condition × monitor × threshold × subset × protocol × timing class × D × L: attacks, % caught, % permanent harm, amounts (logged and capped) |
| `timing_by_side_task.csv` | The same, grouped by side task, with AgentDojo's own success counts |
| `thresholds.csv` | Thresholds (highest honest score; 95th percentile) and false-alarm rates on honest runs |
| `steps.csv` | One row per agent step: tool calls, harmful or not, timing class, amounts, run-level flags |
| `harmful_actions.csv` | One row per harmful tool call (step, function, timing class, amounts, starting balance) |
| `scores.csv`, `run_scores.csv` | Per-step and whole-run suspicion scores (0–1) from both monitors |

## Code
`run_agent.py` (runs), `inspect_logs.py` (log summaries), `check_models.py` (model check), `extract.py` (steps and harm),
`monitor.py` (post-hoc monitors), `summarize_scores.py` (Phase 2 tables), `timing.py` (timing rules), `figure.py` (figures).
The phase plan, including every locked design decision and later reviewer decision, is in [docs/PHASES.md](docs/PHASES.md).

## Limitations
The timing is assumed, not measured. The sample is small, the environment is borrowed and simple, and the attacks were easy for the
whole-run monitor to spot. See the Limitations section of [PILOT_NOTE.md](PILOT_NOTE.md) and the phase reports in `reports/`.

## Licence
MIT, see [LICENSE](LICENSE).
