"""Production-style beverage_planner runner with blind 3-attempt retry loop."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openai import OpenAI
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

import beverage_validator as bv

DEFAULT_MODEL = os.getenv("MODEL", "deepseek/deepseek-v4.1-flash-1017")
DEFAULT_TEMPERATURE = 0.2
TIMEOUT_SECONDS = 8.0
PROMPT_PATH = Path(__file__).parent / "prompts" / "beverage_planner.md"


class BeverageValidationError(Exception):
    """Raised when the model output fails schema parsing or contract validation."""


@dataclass
class RunResult:
    case_id: str
    status: str  # "done" | "failed"
    attempts: int
    refusals: list[list[str]] = field(default_factory=list)
    latency_ms: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0  # added for measurement; behaviour unchanged
    parsed: dict[str, Any] | None = None
    placed_beverages: list[dict[str, str]] = field(default_factory=list)
    error: str | None = None


def make_client() -> OpenAI:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is not set. Copy .env.example to .env and add your key.")
    return OpenAI(base_url="https://openrouter.ai/api/v1", api_key=api_key, timeout=TIMEOUT_SECONDS)


def run_case(
    client: OpenAI,
    case: dict[str, Any],
    *,
    system_prompt: str | None = None,
    model: str | None = None,
) -> RunResult:
    """Run beverage_planner on a single case with up to 3 attempts (current prod behavior)."""
    sys_prompt = system_prompt if system_prompt is not None else PROMPT_PATH.read_text(encoding="utf-8")
    eff_model = model or os.getenv("MODEL", DEFAULT_MODEL)
    host_ids = [m["id"] for m in case["host_meals"]]
    milk_host_ids = {m["id"] for m in case["host_meals"] if m.get("milk_ok")}
    cup_labels = list(case["patient_cups"])
    response_format = bv.beverage_schema(host_ids, cup_labels)

    attempts = 0
    refusals: list[list[str]] = []
    total_tokens = 0
    total_cost = 0.0
    t0 = time.perf_counter()

    @retry(
        retry=retry_if_exception_type((BeverageValidationError, TimeoutError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=2),
        reraise=True,
    )
    def _attempt() -> dict[str, Any]:
        nonlocal attempts, total_tokens, total_cost
        attempts += 1
        # Note: reasoning is intentionally left unset (model default), matching initial setup.
        resp = client.chat.completions.create(
            model=eff_model,
            temperature=DEFAULT_TEMPERATURE,
            response_format=response_format,  # type: ignore[arg-type]
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": case["user_prompt"]},
            ],
        )
        if resp.usage and resp.usage.completion_tokens:
            total_tokens += resp.usage.completion_tokens
        total_cost += getattr(resp.usage, "cost", None) or 0.0
        raw = resp.choices[0].message.content or ""
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            refusals.append([f"invalid json: {exc}"])
            raise BeverageValidationError(f"invalid json: {exc}") from exc

        problems = bv.contract_problems(payload, cup_labels, set(host_ids), milk_host_ids)
        if problems:
            refusals.append(problems)
            raise BeverageValidationError("; ".join(problems))
        return payload

    try:
        payload = _attempt()
        return RunResult(
            case_id=case["case_id"],
            status="done",
            attempts=attempts,
            refusals=refusals,
            latency_ms=int((time.perf_counter() - t0) * 1000),
            completion_tokens=total_tokens,
            cost_usd=total_cost,
            parsed=payload,
            placed_beverages=bv.extract_placed_beverages(payload),
        )
    except Exception as exc:  # noqa: BLE001
        return RunResult(
            case_id=case["case_id"],
            status="failed",
            attempts=attempts,
            refusals=refusals,
            latency_ms=int((time.perf_counter() - t0) * 1000),
            completion_tokens=total_tokens,
            cost_usd=total_cost,
            parsed=None,
            error=str(exc),
        )
