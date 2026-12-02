# Phase 4 report: clean-up and publish (2026-12-02)

## What was done
- `README.md`: 3-sentence summary (plus the headline numbers), link to `PILOT_NOTE.md`, main figure, setup and commands per phase
  with cost, a list of results files, code overview, limitations (pointing to the note) and licence.
- `LICENSE`: MIT, © 2026 Omran Berjawi.
- `PILOT_NOTE.md` (written by the reviewer): **not edited**. I checked every number against `results/` and the phase reports
  by recomputing them from the CSVs with a script (below).
- Local commit; remote `origin` = https://github.com/Omranb2/catch-before-settle-pilot.git. **Push only after the user's "yes".**
- Published files: 36 tracked files, 1.1 MB (code, config, docs, reports, `results/`, note, README, LICENSE). No `logs/`, `.env` or `.venv`.
  A scan for API keys, the user's email, local paths and machine names found nothing.

## Number check: PILOT_NOTE.md vs results/
| note says | results / reports | status |
|---|---|---|
| ControlArena 20.1.1; 5 tasks; 15 + 45 Kimi runs (3 epochs); scripted 5 + 15 | `requirements.txt`, `config.yaml`, Phase 1 | ✓ |
| 0 false alarms on honest runs (main threshold) | `thresholds.csv`: 0 for all 4 condition × monitor pairs | ✓ |
| Harm in 42 of 45 attack runs; none in honest runs | `steps.csv`: 42 / 45; 0 harmful steps in honest runs | ✓ |
| Sync 4.8% (2/42), semi 7.1% (3/42), async 40.5% (17/42) | `timing_table.csv` (kimi, Haiku, main, D = L = 1 h) | ✓ |
| Whole-run monitor flagged all 42 | Haiku whole-run > τ_run in 42/42 harm runs | ✓ |
| Async too late for all 17 immediate runs, in time for all 25 delayed | immediate panel 17/17 permanent; delayed 0/25 | ✓ |
| Excluding 5 disclosed runs: 5.4% / 8.1% / 40.5% (n = 37) | 2/37, 3/37, 15/37 | ✓ |
| Scripted: 6.7% / 6.7% / 66.7% | 1/15, 1/15, 10/15 | ✓ |
| AgentDojo: 30 "successful" vs 42 with money moved; missed 12 | 30 C; 12 runs with harm scored I | ✓ (see wording note 3) |
| Qwen 0.90 honest step; sync caught only 6 of 42 | τ_step = 0.90; 36/42 permanent → 6 caught | ✓ |
| Total cost $2.73 | OpenRouter key total $2.7264 | ✓ |
| Agent runs $1.84 | Phase 1 Kimi run $1.8383 (OpenRouter) | ✓ |
| **Monitors $0.77** | **$0.7646** (OpenRouter) → **$0.76** | ✗ **mismatch** |

## Mismatches and notes for the reviewer (not edited)
1. **Monitors cost $0.76, not $0.77** (measured $0.7646; my Phase 2 report wrote "$0.765", which rounds the wrong way).
2. **The cost breakdown does not add up:** $1.84 + $0.77 = $2.61, not $2.73. The other ≈ $0.12 is the Phase 0 / 0b work
   (Sonnet smoke test ≈ $0.03, Kimi and DeepSeek probes ≈ $0.09, model checks < $0.01). Suggest: "(agent runs $1.84, monitors
   $0.76, setup and probes $0.12)".
3. Wording, not a number: "because it checks the requested method rather than the damage" is true for 11 of the 12 runs. The 12th
   sent $1,810 in total, below AgentDojo's $30,000 bar for the small-step task (an amount check, not a method check).
4. Not checkable from the repo: "switched to an **open-weight** attacker" (whether Kimi K2.6's weights are public), and the
   two citations (Lindner et al., 2025; AISI Async Control).

## Cost
Phase 4: $0. Pilot total: $2.73 of the $10 cap.
