# AI Engineer Take-Home Assignment — Beverage Planner Reliability & Latency

## Background (Production Incident)

Our diet-plan pipeline includes a **`beverage_planner`** LLM step that decides which tea, coffee, and plain milk to keep for a patient and attaches each beverage to an existing meal slot.

Over the last 24 hours in production, `beverage_planner` has been our **#1 validation-failure and retry offender**:
- **~10% of runs** hit validation refusals and require retries.
- **~5% of runs** exhaust all 3 attempts (`BeverageStatus.FAILED`), which **silently drops all tea, coffee, and milk** from the patient's diet chart.
- Latency is also higher than we'd like on the critical path of chart generation.

## Your Goal

1. **Eliminate the validation failures & retries** (bring attempt-1 pass rate as close to 100% as possible, with ~0% exhausted runs).
2. **Reduce end-to-end latency** (keep p95 well under our 8s timeout; bonus points if you can get p95 runtime under 3 seconds).
3. **Do not regress output quality** — verify your changes against the provided 100-case dataset (`data/cases.json`: 21 production failure cases + 79 regression cases).

> You are **encouraged** to use AI coding agents if helpful — we evaluate your engineering judgment and decisions, not typing speed.

---

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Add your OPENROUTER_API_KEY in .env
```

Run a quick 10-case smoke test:
```bash
python eval.py --limit 10
```

Run the full 100-case benchmark:
```bash
python eval.py
```

### Files Provided
- `prompts/beverage_planner.md` — current production system prompt
- `beverage_validator.py` — current production 5-key JSON schema and contract validator
- `runner.py` — current production 3-attempt retry runner (`deepseek/deepseek-v4.1-flash-1017`, `temperature=0.2`)
- `eval.py` — starter evaluation script
- `data/cases.json` — 100 anonymized production cases (`21` `failing_in_prod` + `79` `regression`), each with `user_prompt`, `host_meals`, `patient_cups`, and `golden_output` (expected output only)

---

## Required Deliverables

Please submit your solution **only via a private GitHub repository** and add **`@divyanshjain-git`** as a collaborator — please do **not** upload this assignment or dataset to a public repository.

Expected repository structure:

```text
.
├── prompts/
│   └── beverage_planner.md      # Your updated prompt
├── beverage_validator.py        # Updated if you changed schema/validation
├── runner.py                    # Updated if you changed model/retry/config
├── eval.py                      # Updated if you improved evaluation
├── ITERATIONS.md                # Chronological v0 -> final log (hypothesis, changes, metrics, regressions)
├── report.md                    # Concise final summary of findings, numbers, and recommendations
├── eval_logs/                   # Saved eval outputs for each iteration (e.g., v0.json, v1.json, ...)
├── agent_log.md                 # Append-only per-turn prompt log if an AI coding agent was used (see AGENTS.md)
└── transcripts/                 # All exported AI coding agent session transcripts (required if an agent was used)
```

> **AI Agent Transcripts:** If you used an AI coding agent (Claude Code, Codex, Antigravity, Cursor, etc.), **all exported session transcripts are expected** in `transcripts/` (e.g., `/export` or `~/.claude/projects/.../*.jsonl` for Claude Code, `~/.codex/sessions/.../*.jsonl` for Codex, `transcript.jsonl` for Antigravity, or Export Chat in Cursor), alongside `agent_log.md`.

We will spend 25 minutes in the follow-up review walking through your traces and running your final solution live on a few unseen edge cases.
