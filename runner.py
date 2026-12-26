"""beverage_planner runner: one fast attempt, a hard time budget, and never a silent drop."""

from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openai import OpenAI

import beverage_validator as bv

DEFAULT_MODEL = os.getenv("MODEL", "deepseek/deepseek-v4.1-flash-1017")
DEFAULT_TEMPERATURE = 0.0
MAX_ATTEMPTS = 3
ATTEMPT_SECONDS = 4.0
TIMEOUT_SECONDS = 8.0  # wall clock for the whole step, all attempts included
MAX_TOKENS = 300  # a normal reply is about 100; this bounds a runaway one
PROMPT_PATH = Path(__file__).parent / "prompts" / "beverage_planner.md"
OPENROUTER_OPTIONS = {
    # The model thinks by default (about 5,300 tokens a case), which was nearly all of the latency.
    "reasoning": {"enabled": False},
    "provider": {
        "require_parameters": True,  # only providers that enforce the JSON schema
        "sort": "latency",
        "max_price": {"prompt": 0.3, "completion": 1.2},  # USD per million tokens
    },
}

# The HTTP timeout restarts on every byte, and OpenRouter sends keep-alive bytes while a request waits,
# so it never fires (one v0 case ran 190 s with an 8 s timeout). Waiting on a thread gives a real limit.
_CALLS = ThreadPoolExecutor(max_workers=64, thread_name_prefix="beverage-llm")


@dataclass
class RunResult:
    case_id: str
    status: str  # "done" | "failed"
    attempts: int
    refusals: list[list[str]] = field(default_factory=list)
    latency_ms: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    parsed: dict[str, Any] | None = None
    placed_beverages: list[dict[str, str]] = field(default_factory=list)
    error: str | None = None
    fallback: bool = False  # True: no model attempt worked; placed from the cup table, needs review
    adjustments: list[str] = field(default_factory=list)  # limits applied in code after a valid reply
    provider: str | None = None


def make_client() -> OpenAI:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is not set. Copy .env.example to .env and add your key.")
    # max_retries=0: the SDK's own silent retries would stack on top of ours.
    return OpenAI(
        base_url="https://openrouter.ai/api/v1", api_key=api_key, timeout=TIMEOUT_SECONDS, max_retries=0
    )


def run_case(
    client: OpenAI,
    case: dict[str, Any],
    *,
    system_prompt: str | None = None,
    model: str | None = None,
) -> RunResult:
    """Run beverage_planner on a single case: up to 3 attempts inside one 8-second budget."""
    # Reject an unusable ID before timing the run or spending a model attempt.
    case_id = case.get("case_id")
    if not isinstance(case_id, str) or not case_id.strip():
        return RunResult(
            case_id="<missing>",
            status="failed",
            attempts=0,
            error="Invalid case: case_id must be a non-empty string.",
        )

    t0 = time.perf_counter()
    sys_prompt = system_prompt if system_prompt is not None else PROMPT_PATH.read_text(encoding="utf-8")
    # Build meal eligibility for local placement and reply options for the model.
    rules = bv.Rules.from_case(case)
    allowed = bv.allowed_codes(case["host_meals"], rules)
    cups = bv.cup_table(case, rules)
    options = bv.reply_options(case, cups, rules)
    # Build the request once. Retries reuse the same prompt, schema, and options.
    request = {
        "model": model or DEFAULT_MODEL,
        "temperature": DEFAULT_TEMPERATURE,
        "max_tokens": MAX_TOKENS,
        "response_format": bv.beverage_schema(options),
        "extra_body": OPENROUTER_OPTIONS,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": bv.build_prompt(case, cups)},
        ],
    }
    result = RunResult(case_id=case_id, status="done", attempts=0)
    payload: dict[str, Any] | None = None

    while payload is None and result.attempts < MAX_ATTEMPTS:
        # Stop starting model calls when less than half a second is left in the budget.
        left = TIMEOUT_SECONDS - (time.perf_counter() - t0)
        if left < 0.5:
            break
        result.attempts += 1
        try:
            # Bound how long this caller waits. A timed-out wait can leave the request running.
            resp = _CALLS.submit(client.chat.completions.create, **request).result(
                timeout=min(ATTEMPT_SECONDS, left)
            )
            # Count reported usage before checking whether the response is usable.
            if resp.usage:
                result.completion_tokens += resp.usage.completion_tokens or 0
                result.cost_usd += getattr(resp.usage, "cost", None) or 0.0
            result.provider = getattr(resp, "provider", None)
            reply = json.loads(resp.choices[0].message.content or "")
            # Check that each model decision is an allowed value for this case.
            problems = bv.contract_problems(reply, options)
        except Exception as exc:  # noqa: BLE001  (timeout, API error or bad JSON: all mean "try again")
            problems = [f"{type(exc).__name__}: {exc}"[:300]]
        if problems:
            result.refusals.append(problems)
        else:
            payload = reply

    # If no reply passes, create decisions locally and flag the fallback for review.
    if payload is None:
        payload = bv.fallback_payload(case, cups, options)
        result.fallback = True
        result.error = "; ".join(result.refusals[-1]) if result.refusals else "time budget spent"
    result.parsed = payload
    # Either payload follows the same local placement rules. Timing includes this work.
    result.placed_beverages, result.adjustments = bv.place_beverages(
        bv.assign_cups(payload, cups, case["host_meals"], allowed, rules), case["host_meals"], rules
    )
    result.latency_ms = int((time.perf_counter() - t0) * 1000)
    return result
