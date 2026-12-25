"""Evaluation script for beverage_planner.

Usage:
    python eval.py                              # all 100 cases, judge on
    python eval.py --limit 10                   # quick smoke test on the first 10 cases
    python eval.py --sample 40                  # all production failures + evenly spaced regression cases
    python eval.py --no-judge --out eval_logs/v1.json
    python eval.py --rejudge eval_logs/v1.json  # judge saved outputs, no planner calls
    python eval.py --v0 --sample 40             # the original planner, kept in baseline_v0/

Every run compares the downstream handoff with the golden in plain Python (free). The LLM judge
only sees the cases that differ from the golden, because an identical handoff is a pass.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
if "--v0" in sys.argv:
    sys.path.insert(0, str(Path(__file__).parent / "baseline_v0"))

import runner  # noqa: E402  (reads MODEL from the environment on import)

CASES_PATH = Path(__file__).parent / "data" / "cases.json"
DEFAULT_JUDGE_MODEL = os.getenv("JUDGE_MODEL", "openai/gpt-4.1-mini")

JUDGE_SYSTEM = """You are grading the beverage placements of a diet-plan step against a golden reference.
Both sides list only the beverages given, as code + meal id. The golden is one good answer, not the only one.
Judge the candidate against the patient input. PASS when it respects the agreed tea/coffee changes, the cup
limit, the timing rules and milk preferences, and differs from the golden only in a clinically equivalent way.
FAIL when it drops a beverage the patient should keep, adds one they should not have, ignores an agreed change
(for example sugar), or puts a cup at a clearly worse time than the golden.
Return JSON: {"verdict": "pass" | "fail", "reason": "<1-2 concise sentences>"}."""


def pairs(rows: list[dict[str, str]]) -> list[tuple[str, str]]:
    return sorted((r["attach_to"], r["code"]) for r in rows)


def judge_output(
    client: OpenAI, case: dict[str, Any], placed: list[dict[str, str]], judge_model: str
) -> tuple[str, str, float]:
    """Return (verdict, reason, cost). A judge that errors is reported as "error", never as a fail."""
    user_msg = (
        f"### Patient Input\n{case['user_prompt']}\n\n"
        f"### Golden Reference\n{json.dumps(case['golden_output']['beverages'])}\n\n"
        f"### Candidate\n{json.dumps(placed)}"
    )
    try:
        resp = client.with_options(timeout=30).chat.completions.create(
            model=judge_model,
            temperature=0.0,
            max_tokens=200,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": JUDGE_SYSTEM}, {"role": "user", "content": user_msg}],
        )
        parsed = json.loads(resp.choices[0].message.content or "")
        verdict = "pass" if str(parsed.get("verdict")).strip().lower() == "pass" else "fail"
        return verdict, str(parsed.get("reason", "")), getattr(resp.usage, "cost", None) or 0.0
    except Exception as exc:  # noqa: BLE001
        return "error", f"judge error: {exc}"[:200], 0.0


def pick_cases(cases: list[dict[str, Any]], limit: int, sample: int, ids: str) -> list[dict[str, Any]]:
    if ids:
        wanted = {f"case_{int(i):03d}" for i in ids.split(",")}
        return [c for c in cases if isinstance(case_id := c.get("case_id"), str) and case_id in wanted]
    if sample:
        failing = [c for c in cases if c["split"] == "failing_in_prod"]
        regression = [c for c in cases if c["split"] != "failing_in_prod"]
        n = max(0, sample - len(failing))
        return failing + [regression[i * len(regression) // n] for i in range(n)]
    return cases[:limit] if limit else cases


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    lats = sorted(r["latency_ms"] for r in rows)

    def quality(sub: list[dict[str, Any]]) -> dict[str, Any]:
        judged = [r for r in sub if r["verdict"] in ("pass", "fail")]
        return {
            "n": len(sub),
            "exact_golden_match": sum(r["exact"] for r in sub),
            "same_meals_as_golden": sum(r["same_meals"] for r in sub),
            "exact_or_judge_pass": sum(r["verdict"] == "pass" for r in judged),
            "judged": len(judged),
        }

    return {
        "cases": n,
        # A fallback still serves the patient, but no model reply passed, so it is never a contract pass.
        "contract_pass_final": sum(r["status"] == "done" and not r.get("fallback") for r in rows),
        "contract_pass_attempt_1": sum(
            r["status"] == "done" and not r.get("fallback") and r["attempts"] == 1 for r in rows
        ),
        "exhausted": sum(
            (r["status"] == "failed" and r["attempts"] > 0) or bool(r.get("fallback")) for r in rows
        ),
        "invalid_inputs": sum(r["status"] == "failed" and r["attempts"] == 0 for r in rows),
        "fallback_used": sum(bool(r.get("fallback")) for r in rows),
        "retries": sum(max(0, r["attempts"] - 1) for r in rows),
        "p50_ms": lats[n // 2],
        "p95_ms": lats[min(n - 1, int(n * 0.95))],
        "max_ms": lats[-1],
        "avg_completion_tokens": round(sum(r["completion_tokens"] for r in rows) / n, 1),
        "planner_cost_usd": round(sum(r["cost_usd"] for r in rows), 5),
        "judge_cost_usd": round(sum(r.get("judge_cost_usd", 0) for r in rows), 5),
        "quality_all": quality(rows),
        "quality_failing_in_prod": quality([r for r in rows if r["split"] == "failing_in_prod"]),
        "quality_regression": quality([r for r in rows if r["split"] != "failing_in_prod"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate beverage_planner on production cases.")
    parser.add_argument("--limit", type=int, default=0, help="Run only the first N cases (0 = all).")
    parser.add_argument("--sample", type=int, default=0, help="All production failures + spread regression cases.")
    parser.add_argument("--ids", type=str, default="", help="Comma-separated case numbers, e.g. 1,23,47.")
    parser.add_argument("--concurrency", type=int, default=10, help="Parallel worker threads.")
    parser.add_argument("--model", type=str, default=None, help="Override candidate model.")
    parser.add_argument("--judge-model", type=str, default=DEFAULT_JUDGE_MODEL, help="Override judge model.")
    parser.add_argument("--no-judge", action="store_true", help="Skip LLM judge.")
    parser.add_argument("--rejudge", type=str, default="", help="Judge a saved log instead of running the planner.")
    parser.add_argument("--v0", action="store_true", help="Run the original planner from baseline_v0/.")
    parser.add_argument("--max-cost", type=float, default=0.10, help="Start no new case after this many USD.")
    parser.add_argument("--out", type=str, default="", help="Write per-case results and the summary as JSON.")
    args = parser.parse_args()

    all_cases: list[dict[str, Any]] = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    by_id = {
        case_id: case
        for case in all_cases
        if isinstance(case_id := case.get("case_id"), str) and case_id.strip()
    }
    client = runner.make_client()
    spent = 0.0
    lock = threading.Lock()

    def _plan(case: dict[str, Any]) -> dict[str, Any] | None:
        nonlocal spent
        if spent >= args.max_cost:
            return None
        case_id = case.get("case_id")
        if args.v0 and (not isinstance(case_id, str) or case_id not in by_id):
            # Keep the historical runner unchanged.
            res = runner.RunResult(
                case_id="<missing>", status="failed", attempts=0,
                error="Invalid case: case_id must be a non-empty string.",
            )
        else:
            res = runner.run_case(client, case, model=args.model)
        with lock:
            spent += res.cost_usd
        return {"split": case["split"], **res.__dict__}

    def _grade(row: dict[str, Any]) -> dict[str, Any]:
        nonlocal spent
        if row["status"] == "failed" and row["attempts"] == 0:
            row.update(golden=None, exact=False, same_meals=False, verdict="fail", reason=row["error"])
            return row
        case = by_id[row["case_id"]]
        golden = pairs(case["golden_output"]["beverages"])
        got = pairs(row["placed_beverages"])
        row["golden"] = golden
        row["exact"] = row["status"] == "done" and got == golden
        row["same_meals"] = row["status"] == "done" and [m for m, _ in got] == [m for m, _ in golden]
        if row["exact"]:
            row["verdict"], row["reason"] = "pass", "identical to golden"
        elif row["status"] != "done":
            row["verdict"], row["reason"] = "fail", "no valid output"
        elif args.no_judge or spent >= args.max_cost:
            row["verdict"], row["reason"] = "skipped", ""
        else:
            verdict, reason, cost = judge_output(client, case, row["placed_beverages"], args.judge_model)
            row["verdict"], row["reason"], row["judge_cost_usd"] = verdict, reason, cost
            with lock:
                spent += cost
        return row

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        if args.rejudge:
            rows = json.loads(Path(args.rejudge).read_text(encoding="utf-8"))["rows"]
        else:
            picked = pick_cases(all_cases, args.limit, args.sample, args.ids)
            rows = [r for r in pool.map(_plan, picked) if r]
            if len(rows) < len(picked):
                print(f"!! stopped at --max-cost: {len(rows)}/{len(picked)} cases ran")
        rows = list(pool.map(_grade, rows))
    if not rows:
        raise SystemExit("no cases ran")

    summary = summarize(rows)
    print(f"\n=== Beverage Planner Eval ({len(rows)} cases, {time.perf_counter() - t0:.0f}s) ===")
    for key, value in summary.items():
        print(f"  {key:26} {value}")
    out = args.out or args.rejudge
    if out:
        Path(out).write_text(json.dumps({"summary": summary, "rows": rows}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
