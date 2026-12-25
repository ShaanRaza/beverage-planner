"""Live checks on made-up patients that are not in data/cases.json. Costs about $0.003. Run: python edge_cases.py"""

from dotenv import load_dotenv

load_dotenv()

import runner  # noqa: E402

SUGARY = "tea with milk, with sugar"
UNTIMED = "no time or part of the day said"


def make(name, *, cups=(), habit="", changes="none", wake="07:00", sleep="23:00", hosts=(), limit=3, gap=30,
         recall="Breakfast, lunch and dinner are home food.", mode="default", food="vegetarian", extra=""):
    rows = "\n".join(f"| `{label}` | {drink} | {when} |" for label, drink, when in cups)
    table = f"{len(cups)} cups a day:\n\n| Cup | Drink | When now (from the call) |\n|---|---|---|\n{rows}"
    prompt = (
        f"### Tea and coffee the patient drinks\n\n- Habit: {habit}\n- Agreed changes to tea or coffee: {changes}\n"
        f"- Wake time: {wake}. Sleep time: {sleep}.\n- Thyroid tablet: {'yes' if gap == 60 else 'no'}. "
        f"The first cup given is at least {gap} minutes after wake time.\n- At most {limit} cups in the chart (general limit).\n\n"
        f"{table if cups else 'The patient drinks no tea or coffee.'}\n\n### Current meal routine (recall)\n\n{recall}\n\n"
        "### Agreed diet changes\n\nnone\n\n### Host meals (beverages may attach here)\n\n"
        + "\n".join(f"- `{i}`: {slot} at {t} (milk ok)" for i, slot, t in hosts)
        + f"\n\n### Patient\n\n- Goal: maintain; client mode: {mode}\n- Food preference: {food}\n{extra}"
    )
    return {"case_id": name, "user_prompt": prompt, "patient_cups": [c[0] for c in cups],
            "host_meals": [{"id": i, "slot": slot, "time": t, "milk_ok": True} for i, slot, t in hosts]}


DAY = [("meal_2", "breakfast", "08:00"), ("meal_3", "mid_morning", "11:00"), ("meal_5", "evening_snack", "17:00")]
NIGHT = [("meal_6", "bedtime", "22:30")]
CHECKS = [
    (make("night shift", wake="18:00", sleep="08:00", habit="2 cups milk chai with sugar, on waking and midway through the shift",
          cups=[("18:00 tea", SUGARY, "18:00, on waking"), ("23:00 tea", SUGARY, "23:00, at work")],
          hosts=[("meal_2", "breakfast", "18:45"), ("meal_3", "mid_morning", "22:30"), ("meal_5", "evening_snack", "05:30")]),
     {"meal_2": "TEA_MILK_SUGAR", "meal_3": "TEA_MILK_SUGAR"}),
    (make("no legal meal for tea", habit="2 cups milk chai with sugar, times not mentioned",
          cups=[("tea", SUGARY, UNTIMED), ("tea 2", SUGARY, UNTIMED)], hosts=NIGHT), {}),
    (make("vegan, muscle building", habit="Does not drink tea or coffee", mode="muscle_building", food="vegan", hosts=DAY + NIGHT), {}),
    (make("no host meals", habit="1 cup milk chai with sugar", cups=[("tea", SUGARY, UNTIMED)]), {}),
    (make("diabetic, sugary tea", habit="2 cups milk chai with sugar, times not mentioned", hosts=DAY,
          cups=[("tea", SUGARY, UNTIMED), ("tea 2", SUGARY, UNTIMED)],
          extra="- Diabetes or prediabetes: no sugar in any tea or coffee cup."),
     {"meal_2": "TEA_MILK_NO_SUGAR", "meal_5": "TEA_MILK_NO_SUGAR"}),
    (make("ten cups", habit="10 cups milk chai with sugar, times not mentioned", hosts=DAY,
          cups=[(f"tea {i}", SUGARY, UNTIMED) for i in range(1, 11)]),
     {m[0]: "TEA_MILK_SUGAR" for m in DAY}),
    (make("green tea after dinner", habit="1 green tea without sugar after dinner", hosts=DAY + NIGHT,
          cups=[("after-dinner green tea", "green tea, no sugar", "after dinner, no time said")]),
     {"meal_5": "GREEN_TEA_NO_SUGAR"}),
    (make("missing table, no count", habit="Drinks sweet milk chai all day, count not said", hosts=DAY),
     {m[0]: "TEA_MILK_SUGAR" for m in DAY}),
    (make("thyroid tablet, early breakfast", gap=60, habit="1 milk coffee with sugar on waking",
          cups=[("waking coffee", "coffee with milk, with sugar", "on waking, no time said")],
          hosts=[("meal_2", "breakfast", "07:30"), *DAY[1:]]), {"meal_3": "COFFEE_MILK_SUGAR"}),
    (make("milk at night plus tea", habit="1 cup milk chai with sugar at 08:00", hosts=DAY + NIGHT,
          cups=[("08:00 tea", SUGARY, "08:00, with breakfast")], recall="She drinks a glass of cow milk before sleeping."),
     {"meal_2": "TEA_MILK_SUGAR", "meal_6": "COW_MILK"}),
    # Agreed changes, in wordings that are not in the data.
    (make("one of three swapped for buttermilk", habit="3 cups milk chai with sugar, times not mentioned", hosts=DAY,
          changes="Have a glass of buttermilk in place of one of the teas (agreed)",
          cups=[("tea", SUGARY, UNTIMED), ("tea 2", SUGARY, UNTIMED), ("tea 3", SUGARY, UNTIMED)]),
     {"meal_2": "TEA_MILK_SUGAR", "meal_5": "TEA_MILK_SUGAR"}),
    (make("only coffee becomes herbal", habit="1 milk coffee with sugar at 11:00", hosts=DAY,
          changes="Swap the coffee for chamomile tea or hot water",
          cups=[("11:00 coffee", "coffee with milk, with sugar", "11:00, mid-morning")]), {"meal_3": "GREEN_TEA_NO_SUGAR"}),
    (make("evening cup given up", habit="2 cups milk chai with sugar, 08:00 and 17:00", hosts=DAY,
          changes="Stop the evening tea and have fruit then (agreed)",
          cups=[("08:00 tea", SUGARY, "08:00, with breakfast"), ("17:00 tea", SUGARY, "17:00, evening")]),
     {"meal_2": "TEA_MILK_SUGAR"}),
    (make("change refused", habit="2 cups milk chai with sugar, times not mentioned", hosts=DAY,
          changes="Refused: replace both teas with green tea", cups=[("tea", SUGARY, UNTIMED), ("tea 2", SUGARY, UNTIMED)]),
     {"meal_2": "TEA_MILK_SUGAR", "meal_5": "TEA_MILK_SUGAR"}),
    (make("coffee stops, tea stays", habit="1 milk coffee with sugar on waking, 1 milk chai with sugar at 17:00", hosts=DAY,
          changes="Give up coffee completely (agreed)",
          cups=[("waking coffee", "coffee with milk, with sugar", "on waking, no time said"), ("17:00 tea", SUGARY, "17:00, evening")]),
     {"meal_5": "TEA_MILK_SUGAR"}),
]

if __name__ == "__main__":
    client = runner.make_client()
    passed = 0
    for case, want in CHECKS:
        res = runner.run_case(client, case)
        got = {b["attach_to"]: b["code"] for b in res.placed_beverages}
        ok = got == want and not res.fallback
        passed += ok
        print("ok  " if ok else "FAIL", case["case_id"], f"{res.latency_ms}ms", "" if ok else f"got {got}, want {want}; {res.parsed}")
    print(f"{passed}/{len(CHECKS)}")
