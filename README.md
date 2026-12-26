# Beverage Planner

Beverage Planner turns a drink routine and a fixed meal schedule into a list of beverages to attach to meals. It supports tea, coffee, and plain milk. An LLM interprets choices like “skip my evening tea,” and Python places the drinks that remain.

## How it works

```mermaid
flowchart LR
    Input["Drink routine and existing meal slots"] --> Runner["Python runner"]
    Runner --> Model["OpenRouter LLM<br/>One decision per cup"]
    Model --> Check["Validate drink choices"]
    Check --> Placement["Python applies placement rules"]
    Placement --> Output["Drink codes and meal IDs"]
```

Each cup gets a required field, so the model can explicitly keep, change, or drop it. Python uses the available meal IDs and enforces placement constraints such as one drink per meal, cup limits, and spacing. If no valid model reply arrives within the request budget, the runner returns a flagged fallback.

## Run locally

Use Python 3.12 or later.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python test_beverage.py
```

The tests run offline against synthetic cases and fake model responses. They cover placement, timing, retries, fallback, and missing case IDs. [GitHub Actions](.github/workflows/ci.yml) runs the same tests on pushes and pull requests.

To try the planner with a live model, copy `.env.example` to `.env` and set `OPENROUTER_API_KEY`. Live runs send the selected synthetic case prompts to OpenRouter and can incur API charges.

```bash
python eval.py --limit 1 --no-judge --out results.json
```

Remove `--limit 1` to run all 16 examples. Omit `--no-judge` to let a second model assess placements that differ from the expected answer. The evaluator reports first-attempt passes, retries, fallbacks, latency, and exact matches. Judge latency is outside the planner timing.

For the first example, the expected handoff is:

```json
[
  {"code": "TEA_MILK_SUGAR", "attach_to": "meal_2"}
]
```

## Project layout

| Path | Role |
| --- | --- |
| [`runner.py`](runner.py) | Calls the model, validates the response, and handles retries and fallback. |
| [`beverage_validator.py`](beverage_validator.py) | Builds reply constraints and assigns drinks to meals. |
| [`prompts/beverage_planner.md`](prompts/beverage_planner.md) | Planner instructions. |
| [`data/cases.json`](data/cases.json) | Synthetic routines, schedules, and expected placements. |
| [`eval.py`](eval.py) | Runs the benchmark and writes optional per-case JSON results. |

[Architecture and failure handling](docs/architecture.md)
