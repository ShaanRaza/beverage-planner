"""Schema, contract and deterministic rules for beverage_planner.

The model makes the decisions that need reading: keep, drop or change each cup, and whether plain milk
is given. Code does what is arithmetic: which meal each cup joins, the cup limit, spacing and timing.
The reply is one key per cup, so a cup cannot be missing, repeated or renamed. The downstream handoff
([{code, attach_to}]) is unchanged.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

BEVERAGE_NAME = "beverage_planner"
NONE = "none"
DROP = "drop"
NOTES = ("changes", "milk")  # written before the choices, in place of model thinking
LATE = 20 * 60  # a cup from 20:00 on, or after dinner, is a late cup
SLEEP_GAP_MIN = 240
CUP_SPACING_MIN = 120
NO_GREEN_TEA_SLOTS = ("late_night_snack", "bedtime")

DRINK_CODES = frozenset({
    "TEA_MILK_SUGAR",
    "TEA_MILK_NO_SUGAR",
    "TEA_PLAIN_SUGAR",
    "TEA_PLAIN_NO_SUGAR",
    "GREEN_TEA_NO_SUGAR",
    "BLACK_TEA_NO_SUGAR",
    "COFFEE_MILK_SUGAR",
    "COFFEE_MILK_NO_SUGAR",
    "COFFEE_PLAIN_NO_SUGAR",
    "BLACK_COFFEE_NO_SUGAR",
})
MILK_CODES = frozenset({"TONED_MILK", "COW_MILK"})


def _minutes(clock: str | None) -> int | None:
    """"HH:MM" to minutes after midnight; None for "not_mentioned" or anything else."""
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", clock or "")
    return int(m[1]) * 60 + int(m[2]) if m else None


@dataclass(frozen=True)
class Rules:
    """Hard limits for one patient. A value the prompt does not state means no restriction."""

    wake: int | None
    sleep: int | None
    wake_gap: int
    max_cups: int
    no_sugar: bool
    no_milk: bool

    @classmethod
    def from_case(cls, case: dict[str, Any]) -> Rules:
        # shortcut: reads the machine-written lines of the prompt, because the cases carry no structured
        # fields for them; in production pass the upstream values in directly.
        text = case["user_prompt"]

        def find(pattern: str) -> str | None:
            m = re.search(pattern, text)
            return m[1] if m else None

        cups = len(case["patient_cups"])
        limit = int(find(r"At most (\d+) cups? in the chart") or 3)
        return cls(
            wake=_minutes(find(r"Wake time: (\d{1,2}:\d{2})")),
            sleep=_minutes(find(r"Sleep time: (\d{1,2}:\d{2})")),
            wake_gap=int(find(r"at least (\d+) minutes after wake") or 30),
            # An empty cup table can contradict the habit description.
            max_cups=min(limit, cups) if cups else limit,
            no_sugar="no sugar in any tea or coffee" in text,
            no_milk="plan no plain milk" in text or "Food preference: vegan" in text,
        )

    def cup_allowed_at(self, clock: str) -> bool:
        t = _minutes(clock)
        if t is None:
            return True
        if self.wake is None:
            return self.sleep is None or (self.sleep - t) % 1440 >= SLEEP_GAP_MIN
        # Minutes since waking keep times in order even when sleep is after midnight.
        after_wake = (t - self.wake) % 1440
        if self.sleep is None:
            return after_wake >= self.wake_gap
        return self.wake_gap <= after_wake <= (self.sleep - self.wake) % 1440 - SLEEP_GAP_MIN


def allowed_codes(host_meals: list[dict[str, Any]], rules: Rules) -> dict[str, list[str]]:
    """Legal codes per host meal id, always including "none"."""
    # Tea and coffee use timing and sugar rules. Plain milk uses the host's milk flag.
    allowed: dict[str, list[str]] = {}
    for meal in host_meals:
        codes: set[str] = set()
        if rules.cup_allowed_at(meal["time"]):
            codes |= DRINK_CODES
            if rules.no_sugar:
                codes = {c for c in codes if c.endswith("_NO_SUGAR")}
            if meal["slot"] in NO_GREEN_TEA_SLOTS:
                codes.discard("GREEN_TEA_NO_SUGAR")
        if meal.get("milk_ok") and not rules.no_milk:
            codes |= MILK_CODES
        allowed[meal["id"]] = [NONE, *sorted(codes)]
    return allowed


_ROW = re.compile(r"^\| `([^`]+)` \| ([^|]+) \| ([^|]+) \|", re.MULTILINE)
UNTIMED = "no time or part of the day said"


def cup_table(case: dict[str, Any], rules: Rules) -> dict[str, tuple[str, str]]:
    """{label: (drink, when now)} for every cup the model must decide on.

    When the cup table is empty but the habit description mentions cups,
    number the cups up to the limit with no recorded time.
    """
    if case["patient_cups"]:
        rows = {label: (drink, when) for label, drink, when in _ROW.findall(case["user_prompt"])}
        return {label: rows.get(label, (label, UNTIMED)) for label in case["patient_cups"]}
    m = re.search(r"- Habit: (.*)", case["user_prompt"])
    habit = m[1].lower() if m else ""
    drinks = re.search(r"\b(tea|chai|coffees?)\b", habit) and "not drink" not in habit
    denied = re.search(r"\b(no tea|no coffee|never|stopped|quit)\b", habit) and not re.search(r"\d.* cup", habit)
    if not drinks or denied:
        return {}
    return {f"cup {i}": (habit, UNTIMED) for i in range(1, rules.max_cups + 1)}


def build_prompt(case: dict[str, Any], cups: dict[str, tuple[str, str]]) -> str:
    """The patient input, without the false "no tea or coffee" line when the habit disagrees, plus the cup keys."""
    text = case["user_prompt"]
    if cups and not case["patient_cups"]:
        text = text.replace(
            "The patient drinks no tea or coffee.", "The cup table is missing. Use the drink in the Habit line."
        )
    keys = "\n".join(
        f"- `{label}`: {drink}; {when}; code now {_drink_code(drink)}" for label, (drink, when) in cups.items()
    )
    return f"{text}\n\n### Cups to decide\n\n{keys or 'none'}"


def reply_options(
    case: dict[str, Any], cups: dict[str, tuple[str, str]], rules: Rules
) -> dict[str, list[str]]:
    """The allowed values of every key in the reply except the notes."""
    codes = sorted(c for c in DRINK_CODES if not rules.no_sugar or c.endswith("_NO_SUGAR"))
    milk_meals = [] if rules.no_milk else [m["id"] for m in case["host_meals"] if m.get("milk_ok")]
    return {
        **{label: [*codes, DROP] for label in cups},
        "milk_meal": [NONE, *milk_meals],
        "milk_code": sorted(MILK_CODES),
    }


def beverage_schema(options: dict[str, list[str]]) -> dict[str, Any]:
    """Strict schema: short notes first, then one enum per decision."""
    # Cup keys and milk fields come from this case, so each decision gets its own enum.
    properties: dict[str, Any] = {note: {"type": "string"} for note in NOTES}
    properties |= {key: {"type": "string", "enum": values} for key, values in options.items()}
    return {
        "type": "json_schema",
        "json_schema": {
            "name": BEVERAGE_NAME,
            "strict": True,
            "schema": {
                "type": "object",
                "properties": properties,
                "required": list(properties),
                "additionalProperties": False,
            },
        },
    }


def contract_problems(payload: Any, options: dict[str, list[str]]) -> list[str]:
    """Refusal reasons, empty when valid. Repeats the schema because not every provider enforces it."""
    # Check the decision values here. The response schema also covers note fields and extra keys.
    if not isinstance(payload, dict):
        return ["reply is not a JSON object"]
    return [
        f"{key} must be one of its allowed values, got {payload.get(key)!r}"
        for key, values in options.items()
        if payload.get(key) not in values
    ]


def _usual_minute(when: str, hosts: list[dict[str, Any]], rules: Rules) -> int | None:
    """Minutes after midnight the cup is drunk now; None when no time is known."""
    clock = re.match(r"\d{1,2}:\d{2}", when)
    if clock:
        return _minutes(clock[0])
    if "waking" in when:
        return rules.wake if rules.wake is not None else _minutes(hosts[0]["time"])
    for words, slots, default in (
        ("breakfast", ("breakfast",), 9 * 60),
        ("mid-morning", ("mid_morning",), 11 * 60),
        ("afternoon", ("afternoon_snack",), 15 * 60),
        ("evening", ("evening_snack",), 17 * 60),
        ("morning", ("early_morning", "breakfast"), 8 * 60),
        ("lunch", (), 13 * 60),
        ("dinner", (), 21 * 60),
        ("night", (), 21 * 60),
        ("bed", (), 22 * 60),
    ):
        if words in when:
            return next((_minutes(m["time"]) for m in hosts if m["slot"] in slots), default)
    return None


def assign_cups(
    payload: dict[str, Any],
    cups: dict[str, tuple[str, str]],
    host_meals: list[dict[str, Any]],
    allowed: dict[str, list[str]],
    rules: Rules,
) -> dict[str, str]:
    """Give every kept cup a meal, as {meal id: code or "none"}."""
    start = rules.wake or 0
    hosts = sorted(host_meals, key=lambda m: ((_minutes(m["time"]) or 0) - start) % 1440)
    plan = {m["id"]: NONE for m in hosts}
    # Reserve the selected milk meal before assigning tea or coffee.
    if payload["milk_meal"] != NONE:
        plan[payload["milk_meal"]] = payload["milk_code"]
    minute = {m["id"]: ((_minutes(m["time"]) or 0) - start) % 1440 for m in hosts}
    is_open = [m["id"] for m in hosts if DRINK_CODES & set(allowed[m["id"]])]
    if not is_open:
        return plan

    timed: list[tuple[int, str]] = []  # (minutes after waking, code)
    untimed: list[str] = []
    late: list[str] = []
    given_up: set[str] = set()  # meals of dropped cups; an untimed cup must not take their place
    # Group kept cups by timing. Reserve dropped cups' usual slots from untimed replacements.
    for label, (_, when) in cups.items():
        code, usual = payload[label], _usual_minute(when, hosts, rules)
        after_wake = None if usual is None else (usual - start) % 1440
        is_late = "after dinner" in when or "bed" in when or "night" in when or (
            rules.sleep is not None and after_wake is not None
            and after_wake > (rules.sleep - start) % 1440 - SLEEP_GAP_MIN and (usual or 0) >= LATE
        )
        if code == DROP:
            if after_wake is not None and not is_late:
                given_up.add(min(is_open, key=lambda m: abs(minute[m] - after_wake)))
        elif is_late:
            late.append(code)
        elif after_wake is None:
            untimed.append(code)
        else:
            timed.append((after_wake, code))
    if late and not timed and not untimed:
        timed = [(minute[is_open[-1]], late[0])]  # the only cup: keep it, at the last open meal

    given = 0

    # A placement must fit the cup limit, use an empty meal, and allow this drink code.
    def put(meal_id: str, code: str) -> bool:
        nonlocal given
        if given >= rules.max_cups or plan[meal_id] != NONE or code not in allowed[meal_id]:
            return False
        plan[meal_id] = code
        given += 1
        return True

    # 1. Cups whose own nearest meal is free. 2. Cups with no time, spread over the day.
    # 3. The remaining timed cups, on whatever is left.
    timed.sort(key=lambda cup: cup[0])
    waiting = [
        (t, code) for t, code in timed if not put(min(is_open, key=lambda m: abs(minute[m] - t)), code)
    ]
    free = [m for m in is_open if plan[m] == NONE and m not in given_up]
    count = min(len(untimed), len(free), rules.max_cups - given)
    if count > 0:
        # Sugared cups first; the last cup given is a changed or unsugared one when there is any.
        untimed.sort(key=lambda code: code.endswith("_NO_SUGAR"))
        codes = [*untimed[: count - 1], untimed[-1]]
        later_only = count == 1 and given > 0
        meals = [free[-1]] if later_only else [*free[: count - 1], free[-1]] if count > 1 else free[:1]
        for meal_id, code in zip(meals, codes):
            put(meal_id, code)
    for t, code in waiting:
        for meal_id in sorted((m for m in is_open if plan[m] == NONE), key=lambda m: abs(minute[m] - t)):
            if put(meal_id, code):
                break
    return plan


def place_beverages(
    payload: dict[str, Any], host_meals: list[dict[str, Any]], rules: Rules
) -> tuple[list[dict[str, str]], list[str]]:
    """Turn a valid payload into the downstream handoff.

    The limits a JSON schema cannot express (cup count, spacing, one milk) are applied here instead of
    being refused, so they never cost a retry. Every change is returned as a note for monitoring.
    """
    start = rules.wake or 0
    minute = {m["id"]: ((_minutes(m["time"]) or 0) - start) % 1440 for m in host_meals}
    ordered = sorted(minute, key=minute.__getitem__)
    cups = [meal_id for meal_id in ordered if payload[meal_id] in DRINK_CODES]
    milk = [meal_id for meal_id in ordered if payload[meal_id] in MILK_CODES]
    notes: list[str] = []

    # Walk in time order and keep a cup only if it is far enough from the last one kept.
    spaced: list[str] = []
    for meal_id in cups:
        if spaced and minute[meal_id] - minute[spaced[-1]] < CUP_SPACING_MIN:
            notes.append(f"dropped the cup at {meal_id}: under 2 hours after {spaced[-1]}")
        else:
            spaced.append(meal_id)
    while len(spaced) > rules.max_cups:
        # Keep the morning and evening cups; the ones in between go first.
        dropped = spaced.pop(len(spaced) // 2)
        notes.append(f"dropped the cup at {dropped}: over the limit of {rules.max_cups}")
    for extra in milk[1:]:
        notes.append(f"dropped the milk at {extra}: at most one milk")

    # The chart receives only placed codes and meal IDs. Adjustment notes are returned separately.
    placed = [{"code": payload[meal_id], "attach_to": meal_id} for meal_id in [*spaced, *milk[:1]]]
    return sorted(placed, key=lambda b: (b["attach_to"], b["code"])), notes


def _drink_code(drink: str) -> str | None:
    """Map a cup-table drink such as "tea with milk, no sugar" to its code."""
    text = drink.lower()
    sugar = "NO_SUGAR" if "no sugar" in text or "without sugar" in text else "SUGAR"
    if "green tea" in text:
        return "GREEN_TEA_NO_SUGAR"
    if "black coffee" in text:
        return "BLACK_COFFEE_NO_SUGAR"
    if "black tea" in text:
        return "BLACK_TEA_NO_SUGAR" if sugar == "NO_SUGAR" else "TEA_PLAIN_SUGAR"
    kind = "TEA" if re.search(r"tea|chai", text) else "COFFEE" if "coffee" in text else None
    if kind is None:
        return None
    code = f"{kind}_{'MILK' if 'milk' in text else 'PLAIN'}_{sugar}"
    return code if code in DRINK_CODES else f"{kind}_PLAIN_NO_SUGAR"


def fallback_payload(
    case: dict[str, Any], cups: dict[str, tuple[str, str]], options: dict[str, list[str]]
) -> dict[str, Any]:
    """Last resort when every model attempt failed: keep the cups in the table as they are.

    shortcut: does not read agreed changes (it only removes sugar when there are any) or milk habits, so the
    caller must flag the result for review.
    """
    changed = "- Agreed changes to tea or coffee: none" not in case["user_prompt"]
    payload: dict[str, Any] = {note: "fallback: agreed changes not read" for note in NOTES}
    for label, (drink, _) in cups.items():
        code = _drink_code(drink) or DROP
        if (changed or code not in options[label]) and code.endswith("_SUGAR") and not code.endswith("_NO_SUGAR"):
            code = code.replace("_SUGAR", "_NO_SUGAR")
        payload[label] = code
    # The fallback makes no plain-milk placement. The code fills the required reply field.
    return payload | {"milk_meal": NONE, "milk_code": "TONED_MILK"}
