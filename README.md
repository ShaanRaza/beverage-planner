# Beverage Planner

Beverage Planner turns a drink routine and a fixed meal schedule into a list of beverages to attach to meals. It supports tea, coffee, and plain milk. An LLM interprets choices like “skip my evening tea,” and Python places the drinks that remain.

## How one case moves through the project

```mermaid
flowchart TD
    Cases["data/cases.json<br/>Case inputs and expected placements"]
    Start["eval.py<br/>Loads a case and calls the runner"]
    Prompt["prompts/beverage_planner.md<br/>System prompt"]
    Request["runner.py<br/>Combines system prompt, patient input, and JSON schema"]
    Schema["beverage_validator.py<br/>Builds the schema from the case"]
    Model["Planner LLM via OpenRouter<br/>Returns a JSON decision for each cup"]
    Parse["runner.py<br/>Parses the model's JSON"]
    Check{"beverage_validator.py<br/>Are the decisions valid?"}
    Fallback["runner.py<br/>Builds a flagged fallback plan"]
    Place["beverage_validator.py<br/>Assigns drinks to existing meal slots"]
    Return["runner.py<br/>Returns placed beverages, latency, and attempt count"]
    Grade["eval.py<br/>Compares placements with the expected answer"]
    Judge["Optional judge LLM<br/>Grades valid answers that differ"]
    Results["eval.py<br/>Prints the scorecard and can save results.json"]

    Cases -->|Patient case| Start
    Start --> Request
    Start -->|Cup labels and meal slots| Schema
    Prompt -->|System message| Request
    Schema -->|Allowed JSON fields and values| Request
    Request --> Model --> Parse --> Check
    Check -->|Yes| Place --> Return --> Grade
    Check -->|No, retry within budget| Request
    Check -->|Attempts or time exhausted| Fallback --> Place
    Cases -.->|Expected placements| Grade
    Grade -->|Exact match, failed run, or judge skipped| Results
    Grade -->|Valid difference with judge enabled| Judge --> Results
```

1. **Before the model call**, `runner.py` reads the system prompt from Markdown and sends it with the patient details. The validator builds a schema with a required field for each named cup.
2. **After the model replies**, the runner parses the JSON. The validator checks the decisions and applies the meal-placement rules in Python. If a request or response fails, the runner retries within its attempt and time limits, then uses a flagged fallback if needed.
3. **After the runner finishes**, `eval.py` compares the final drink codes and meal IDs with the expected placements. If quality grading is enabled and a valid placement differs, it can ask the judge LLM to assess it. The expected answer stays with the evaluator during planning.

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

## Study notes

Use synthetic `case_014` to follow a cup from the input through the final score.

| Note | What you'll learn |
| --- | --- |
| [Beverage planner](docs/planner.md) | System prompt, drink codes, cup decisions, plain milk, and a complete JSON example. |
| [Runner and retries](docs/runner.md) | Model requests, the earlier backoff schedule, current time limits, and fallback. |
| [Validation and placement](docs/validation.md) | JSON parsing, fixed and per-cup checks, meal placement, and the downstream handoff. |
| [Evaluator and quality judge](docs/evaluator.md) | Reference outputs, grade versus validation, latency percentiles, and benchmark commands. |
| [Failure modes](docs/failure-modes.md) | What can fail at each stage and which errors can stop a whole batch. |

## What each file does

| File | Job |
| --- | --- |
| [`README.md`](README.md) | Introduces the project and shows how to run it. |
| [`eval.py`](eval.py) | Loads test cases, calls the planner, grades placements, and reports reliability, latency, and quality. |
| [`runner.py`](runner.py) | Assembles the model request, parses the reply, and manages retries, time limits, and fallback. |
| [`prompts/beverage_planner.md`](prompts/beverage_planner.md) | Contains the system instructions the runner sends to the planner model. |
| [`beverage_validator.py`](beverage_validator.py) | Builds the case-specific JSON schema, checks model decisions, and assigns drinks to meals. |
| [`data/cases.json`](data/cases.json) | Holds 16 synthetic cases with meal slots, cup labels, and expected placements. |
| [`test_beverage.py`](test_beverage.py) | Tests the planner and evaluator offline using fake model responses. |
| [`requirements.txt`](requirements.txt) | Lists the Python packages needed to run the project. |
| [`.env.example`](.env.example) | Shows how to configure the OpenRouter key and model names locally. |
| [`.gitignore`](.gitignore) | Keeps local credentials, virtual environments, caches, and generated results out of commits. |
| [`.github/workflows/ci.yml`](.github/workflows/ci.yml) | Runs offline tests in GitHub Actions on Python 3.12 and 3.14. |
| [`docs/architecture.md`](docs/architecture.md) | Describes the request lifecycle, retry and fallback paths, and evaluation in more detail. |
