"""Standalone production 5-key schema and validator for beverage_planner.

This mirrors the current production contract before any schema or validator changes.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

BEVERAGE_NAME = "beverage_planner"
REASONING_LINES = 3
TEA_COFFEE = "tea_coffee"
MILK = "milk"
NOT_GIVEN = "not_given"

CUP_HOST_SLOTS = (
    "early_morning",
    "breakfast",
    "mid_morning",
    "afternoon_snack",
    "evening_snack",
    "late_night_snack",
    "bedtime",
)
MILK_HOST_SLOTS = (
    "early_morning",
    "breakfast",
    "mid_morning",
    "evening_snack",
    "bedtime",
    "late_night_snack",
)
NO_GREEN_TEA_SLOTS = ("late_night_snack", "bedtime")

DRINK_CODES = frozenset({
    "TEA_MILK_SUGAR",
    "TEA_MILK_NO_SUGAR",
    "TEA_PLAIN_NO_SUGAR",
    "GREEN_TEA_NO_SUGAR",
    "BLACK_TEA_NO_SUGAR",
    "COFFEE_MILK_SUGAR",
    "COFFEE_MILK_NO_SUGAR",
    "COFFEE_PLAIN_NO_SUGAR",
    "BLACK_COFFEE_NO_SUGAR",
})
MILK_CODES = frozenset({"TONED_MILK", "COW_MILK"})
ALL_CODES = DRINK_CODES | MILK_CODES


def beverage_schema(host_meal_ids: list[str], cup_labels: list[str]) -> dict[str, Any]:
    """Current production 5-key strict JSON schema."""
    attach = [*host_meal_ids, NOT_GIVEN]
    current_cup = {
        "type": "object",
        "properties": {
            "cup": {"type": "string"},
            "drink": {"type": "string"},
            "usual_time": {"type": "string"},
        },
        "required": ["cup", "drink", "usual_time"],
        "additionalProperties": False,
    }
    milk_decision = {
        "type": "object",
        "properties": {
            "give_milk": {"type": "boolean"},
            "code": {"type": "string", "enum": sorted(MILK_CODES)},
            "why": {"type": "string"},
        },
        "required": ["give_milk", "code", "why"],
        "additionalProperties": False,
    }
    beverage_row = {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": [TEA_COFFEE, MILK]},
            "cup": {"type": ["string", "null"]},
            "code": {"type": "string", "enum": sorted(ALL_CODES)},
            "attach_to": {"type": "string", "enum": attach},
        },
        "required": ["kind", "cup", "code", "attach_to"],
        "additionalProperties": False,
    }
    return {
        "type": "json_schema",
        "json_schema": {
            "name": BEVERAGE_NAME,
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "reasoning": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": REASONING_LINES,
                        "maxItems": REASONING_LINES,
                    },
                    "current_cups": {"type": "array", "items": current_cup},
                    "milk_decision": milk_decision,
                    "placement_reasoning": {"type": "array", "items": {"type": "string"}},
                    "beverages": {
                        "type": "array",
                        "items": beverage_row,
                        "maxItems": len(cup_labels) + 1,
                    },
                },
                "required": [
                    "reasoning",
                    "current_cups",
                    "milk_decision",
                    "placement_reasoning",
                    "beverages",
                ],
                "additionalProperties": False,
            },
        },
    }


def contract_problems(
    payload: dict[str, Any],
    cup_labels: list[str],
    host_ids: Collection[str],
    milk_host_ids: Collection[str],
) -> list[str]:
    """Current production validator. Returns a list of refusal reasons (empty when valid)."""
    if not isinstance(payload, dict) or "beverages" not in payload:
        return ["missing beverages key"]
    rows = payload["beverages"]
    if not isinstance(rows, list):
        return ["beverages must be a list"]
    problems: list[str] = []
    if not all(isinstance(row, dict) and {"kind", "cup", "code", "attach_to"} <= set(row) for row in rows):
        return ["every beverage row needs kind, cup, code and attach_to"]
    for row in rows:
        if row["kind"] not in (TEA_COFFEE, MILK):
            problems.append(f"unknown kind {row['kind']!r}")
        if row["code"] not in ALL_CODES:
            problems.append(f"unknown code {row['code']!r}")
        if row["attach_to"] != NOT_GIVEN and row["attach_to"] not in host_ids:
            problems.append(f"attach_to {row['attach_to']!r} is not one of the host meals")
    for row in rows:
        if row["kind"] == MILK and row["attach_to"] != NOT_GIVEN and row["attach_to"] not in milk_host_ids:
            problems.append(f"milk may only join these slots: {', '.join(MILK_HOST_SLOTS)}")
    if problems:
        return problems
    cup_rows = [row for row in rows if row["kind"] == TEA_COFFEE]
    labels = sorted(cup_labels)
    if sorted(str(row["cup"]) for row in cup_rows) != labels:
        problems.append(f"tea_coffee rows must name each cup exactly once: {', '.join(labels) or 'none'}")
    if any(row["code"] not in DRINK_CODES for row in cup_rows):
        problems.append("a tea_coffee row uses a milk code")
    milk_rows = [row for row in rows if row["kind"] == MILK]
    if len(milk_rows) > 1:
        problems.append("at most one milk row")
    if any(row["code"] not in MILK_CODES for row in milk_rows):
        problems.append("a milk row uses a tea or coffee code")
    hosts = [row["attach_to"] for row in rows if row["attach_to"] != NOT_GIVEN]
    if len(hosts) != len(set(hosts)):
        problems.append("a meal takes at most one beverage")
    return problems


def extract_placed_beverages(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Produce the exact downstream handoff ([{code, attach_to}]) consumed by the
    meal-budget and chart-assembler stages."""
    rows = payload.get("beverages") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        return []
    placed = [
        {"code": str(r["code"]), "attach_to": str(r["attach_to"])}
        for r in rows
        if isinstance(r, dict) and r.get("attach_to") and r["attach_to"] != NOT_GIVEN
    ]
    return sorted(placed, key=lambda x: (x["attach_to"], x["code"]))
