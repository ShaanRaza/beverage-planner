# Evaluator and quality judge

[`eval.py`](../eval.py) is the benchmark harness. It loads [`data/cases.json`](../data/cases.json), runs the planner, grades the output, and prints a scorecard. The repository contains 16 synthetic examples. Each includes a case ID, drink routine, meals, cup labels, and an expected beverage list called `golden_output`.

## Follow a case through the evaluator

```mermaid
flowchart TD
    Data["Load data/cases.json"] --> Pick["Select cases"]
    Pick --> Plan["Run runner.py for each selected case"]
    Plan --> Grade{"Compare placements with golden_output"}
    Grade -->|Exact match| Pass["Record pass without judge"]
    Grade -->|Planner failed| Fail["Record fail without judge"]
    Grade -->|Different valid result and judge enabled| Judge["Judge LLM compares the two plans"]
    Grade -->|Judge disabled or cost threshold reached| Skip["Record skipped"]
    Pass --> Report["Summarize and optionally save results"]
    Fail --> Report
    Judge --> Report
    Skip --> Report
```

For synthetic `case_014`, the expected output has the morning tea on `meal_2` and no evening tea. The evaluator sorts both sets of placements and compares the drink codes and meal IDs. If the lists are identical, the case passes without a judge request.

A reply can pass validation and still make a poor decision. For example, it might use a legal sweet tea code even though the patient agreed to reduce sugar. The judge sees the patient input, the reference placements, and the actual placements in a text message containing JSON. It gives a `pass` or `fail` and a short reason. A judge API or parsing problem becomes an `error` verdict in the current evaluator.

The earlier evaluator sent the full parsed candidate reply to the judge, including its explanation fields. The current one compares the smaller list that a chart would actually use.

## Read the scorecard

| Metric | What it tells you |
| --- | --- |
| First-attempt contract pass | A valid model reply arrived on the first try. |
| Final contract pass | A valid model reply arrived on some attempt. Fallbacks are excluded. |
| Retries, exhausted, and fallback used | Extra model attempts, cases that ended without a valid model reply after planning began, and occasions when the runner built a substitute plan. |
| Invalid inputs | Cases rejected before a model attempt, such as a missing case ID. |
| Exact matches | The delivered drink codes and meal IDs agree exactly with the expected list. |
| Exact or judge pass | Exact matches plus differences accepted by the judge. Distinguish this metric from model contract passes. A fallback can match the expected plan. |
| p50, p95, and max | Typical, high-end, and largest planner latency. These use `latency_ms` from the runner and include time spent on retries. |

For **p95**, imagine sorting runs by duration and looking near the slow end of the list. With only 16 examples, the evaluator's p95 index reaches the slowest observation. **p99** describes the slowest few percent of a larger sample. The evaluator doesn't print p99, but you can use the saved per-case timings:

```python
import json
import math
from pathlib import Path

rows = json.loads(Path("results.json").read_text())["rows"]
times = sorted(row["latency_ms"] for row in rows)
if times:
    print("p99_ms", times[math.ceil(0.99 * len(times)) - 1])
```

## Commands to try

```bash
python test_beverage.py                                      # Offline tests, no API key
python eval.py --ids 14 --no-judge --out results.json        # One live planner case
python eval.py --sample 5 --out results.json                 # Five live cases, optional judge
python eval.py --rejudge results.json --out rejudged.json    # Grade saved plans without rerunning the planner
```

Live commands require an OpenRouter key. The judge can add API cost and wall-clock time to the benchmark. The `--max-cost` threshold controls when the evaluator stops starting new work. With parallel workers, already-running requests can still add cost.

[Setup and project overview](../README.md) · [Runner timing](runner.md) · [What can stop the batch](failure-modes.md)
