"""Offline checks (no API calls). Run: python test_beverage.py"""

import json
import time
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import beverage_validator as bv
import eval as benchmark
import runner

CASES = json.loads((Path(__file__).parent / "data" / "cases.json").read_text(encoding="utf-8"))
BY_ID = {c["case_id"]: c for c in CASES}


def fake_client(*replies):
    """A client whose calls return, raise or run each reply in turn."""
    queue = list(replies)

    def create(**_):
        reply = queue.pop(0)
        if callable(reply):
            reply = reply()
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(usage=None, choices=[SimpleNamespace(message=SimpleNamespace(content=reply))])

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def place(case_id, milk=(bv.NONE, "TONED_MILK"), **changes):
    """Place the table's own cups, except those in changes ({label with _ for space: code})."""
    case = BY_ID[case_id]
    rules = bv.Rules.from_case(case)
    cups = bv.cup_table(case, rules)
    options = bv.reply_options(case, cups, rules)
    payload = {label: bv._drink_code(drink) for label, (drink, _) in cups.items()}
    payload |= {k.strip("_").replace("_", " "): v for k, v in changes.items()}
    payload |= {"milk_meal": milk[0], "milk_code": milk[1]}
    assert not bv.contract_problems(payload, options), bv.contract_problems(payload, options)
    plan = bv.assign_cups(payload, cups, case["host_meals"], bv.allowed_codes(case["host_meals"], rules), rules)
    placed, notes = bv.place_beverages(plan, case["host_meals"], rules)
    return {b["attach_to"]: b["code"] for b in placed}


def test_unchanged_cups_land_where_the_golden_puts_them():
    for case in CASES:
        golden = {b["attach_to"]: b["code"] for b in case["golden_output"]["beverages"]}
        if "- Agreed changes to tea or coffee: none" not in case["user_prompt"]:
            continue
        # 030: the golden puts milk on a non-milk meal. 068: a tea change is listed under the diet changes.
        if case["case_id"] in ("case_030", "case_068"):
            continue
        milk = next(((m, code) for m, code in golden.items() if code in bv.MILK_CODES), (bv.NONE, "TONED_MILK"))
        got = place(case["case_id"], milk)
        assert got == golden, (case["case_id"], got, golden)


def test_changed_cups():
    n, green = "TEA_MILK_NO_SUGAR", "GREEN_TEA_NO_SUGAR"
    assert place("case_010", **{"_10:00_tea": "drop", "tea": n, "tea_2": n}) == {"meal_4": n}
    assert place("case_009", tea_5=green) == {"meal_3": green}
    assert place("case_039", tea_3="drop") == {"meal_2": "TEA_MILK_SUGAR", "meal_5": "TEA_MILK_SUGAR"}
    assert place("case_002") == {"meal_2": "TEA_MILK_SUGAR", "meal_4": n}
    assert place("case_098") == {"meal_2": "COFFEE_MILK_SUGAR"}
    assert place("case_045") == {"meal_4": "COFFEE_MILK_SUGAR"}
    assert place("case_005", **{"_08:30_tea": n, "mid-morning_tea": n}) == {"meal_2": n, "meal_4": n}


def test_timing_window():
    rules = bv.Rules(wake=420, sleep=60, wake_gap=30, max_cups=3, no_sugar=False, no_milk=False)
    assert [rules.cup_allowed_at(t) for t in ("07:15", "07:30", "21:00", "21:15", "00:30")] == [
        False, True, True, False, False]


def test_limits_applied_in_code():
    meals = [{"id": f"m{i}", "slot": "x", "time": t, "milk_ok": True}
             for i, t in enumerate(("08:00", "09:00", "12:00", "17:00"))]
    rules = bv.Rules(wake=None, sleep=None, wake_gap=30, max_cups=2, no_sugar=False, no_milk=False)
    placed, notes = bv.place_beverages({m["id"]: "BLACK_TEA_NO_SUGAR" for m in meals}, meals, rules)
    assert [b["attach_to"] for b in placed] == ["m0", "m3"] and len(notes) == 2


def test_no_sugar_offered_to_a_diabetic():
    case = BY_ID["case_022"]
    rules = bv.Rules.from_case(case)
    codes = bv.reply_options(case, bv.cup_table(case, rules), rules)["09:00 tea"]
    assert not any(c.endswith("_SUGAR") and not c.endswith("_NO_SUGAR") for c in codes)


def test_missing_table_is_rebuilt_only_when_the_habit_describes_cups():
    rebuilt = [c["case_id"] for c in CASES if not c["patient_cups"] and bv.cup_table(c, bv.Rules.from_case(c))]
    assert rebuilt == ["case_001", "case_031"]


def test_missing_case_id_returns_error_without_calling_the_llm():
    case = BY_ID["case_028"].copy()
    del case["case_id"]
    client = Mock()

    result = runner.run_case(client, case)

    assert result.case_id == "<missing>"
    assert result.status == "failed"
    assert result.attempts == 0
    assert result.error == "Invalid case: case_id must be a non-empty string."
    client.chat.completions.create.assert_not_called()


def test_eval_records_missing_case_id_and_continues():
    valid = BY_ID["case_028"]
    missing_id = valid.copy()
    del missing_id["case_id"]
    client = Mock()
    good = json.dumps({
        "changes": "", "milk": "", "08:00 tea": "TEA_MILK_SUGAR",
        "milk_meal": "none", "milk_code": "TONED_MILK",
    })
    client.chat.completions.create.side_effect = fake_client(good).chat.completions.create

    with TemporaryDirectory() as directory:
        data = Path(directory) / "cases.json"
        data.write_text(json.dumps([missing_id, valid]))
        output = Path(directory) / "results.json"
        with (
            patch.object(benchmark, "CASES_PATH", data),
            patch.object(benchmark.runner, "make_client", return_value=client),
            patch("sys.argv", ["eval.py", "--out", str(output)]),
            redirect_stdout(StringIO()),
        ):
            benchmark.main()
        report = json.loads(output.read_text())

    invalid_row, valid_row = report["rows"]
    assert invalid_row["case_id"] == "<missing>"
    assert (invalid_row["status"], invalid_row["attempts"], invalid_row["verdict"]) == ("failed", 0, "fail")
    assert invalid_row["reason"] == "Invalid case: case_id must be a non-empty string."
    assert valid_row["exact"] and valid_row["verdict"] == "pass"
    assert report["summary"]["invalid_inputs"] == 1
    assert report["summary"]["exhausted"] == 0
    assert benchmark.pick_cases([missing_id, valid], 0, 0, "28") == [valid]
    client.chat.completions.create.assert_called_once()
    client.with_options.assert_not_called()


def test_retry_then_success():
    good = json.dumps({"changes": "", "milk": "", "08:00 tea": "TEA_MILK_SUGAR", "milk_meal": "none", "milk_code": "TONED_MILK"})
    res = runner.run_case(fake_client(RuntimeError("503"), "not json", good), BY_ID["case_028"])
    assert (res.status, res.attempts, res.fallback, len(res.refusals)) == ("done", 3, False, 2)
    assert res.placed_beverages == [{"code": "TEA_MILK_SUGAR", "attach_to": "meal_2"}]


def test_fallback_keeps_the_cups():
    res = runner.run_case(fake_client("{}", "{}", "{}"), BY_ID["case_007"])
    assert res.fallback and [b["attach_to"] for b in res.placed_beverages] == ["meal_2", "meal_4"]


def test_hung_calls_stop_at_the_budget():
    hang = lambda: time.sleep(1.5) or "{}"  # noqa: E731
    saved = runner.ATTEMPT_SECONDS, runner.TIMEOUT_SECONDS
    runner.ATTEMPT_SECONDS, runner.TIMEOUT_SECONDS = 0.4, 1.0
    try:
        t0 = time.perf_counter()
        res = runner.run_case(fake_client(hang, hang, hang), BY_ID["case_007"])
        assert res.fallback and time.perf_counter() - t0 < 1.2
    finally:
        runner.ATTEMPT_SECONDS, runner.TIMEOUT_SECONDS = saved


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
