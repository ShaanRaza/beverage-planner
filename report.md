# Beverage planner: reliability and latency

The failures came from bookkeeping in the output format, and the latency came from the model thinking by default. Fixing
both gives 100 of 100 valid replies on the first attempt, with p95 at 1.6 s. The final version (v9) lets the model decide
what happens to each cup and lets code place the cups on meals.

| 100 cases | Original | Final |
|---|---|---|
| Valid on attempt 1 | 93 | **100** (99 in one of three later reruns) |
| All attempts failed | 1 | **0** |
| p50 latency | 13.5 s | **0.88 s** |
| p95 latency | 96.9 s | **1.64 s** |
| Output tokens per case | 5,328 | **80** |
| Planner cost per 100 cases | $0.213 | **$0.019** |
| Identical to the golden | 71 | **87** |
| Identical, or accepted by the judge | 79 | **94** |

On the 21 production failures, identical answers went from 12 to 18.

I then ran the final version three more times on all 100 cases (`eval_logs/v9_rerun1.json` to `v9_rerun3.json`). Valid on attempt 1:
100, 100 and 99. In the last run, case 006 hit the 4 s limit once and succeeded on the retry. No run was exhausted or used the
fallback. p95 was 2.54, 1.17 and 2.17 s, and the slowest case took 6.58 s. 87, 85 and 85 were identical, and 95, 94 and 95 passed with the judge.

## Causes

1. **Cup labels.** The contract required one row for every cup label, including cups that are not given. The model
   dropped replaced or extra cups and was refused, although its plan was usable.
2. **Rules checked only afterwards.** "One drink per meal" was refused after the fact instead of being built into the format.
3. **A contradictory input.** When the cup table cannot be built, the prompt says "The patient drinks no tea or coffee"
   under a habit line that says otherwise (cases 001 and 031). No correct answer could pass.
4. **Default thinking**, which was nearly all of the output.
5. **A timeout that did not work.** 63 of 100 original cases ran past the 8 s limit.

## What changed

- **`beverage_validator.py`:** one key per cup, whose value is a drink code or `drop`, plus the milk decision. Every cup is a
  required key, so none can be missing or repeated. Code picks the meal for each kept cup and applies timing, spacing,
  the cup limit and "one milk". Placement is tested offline against the goldens.
- **`runner.py`:** thinking off, a true 8 s budget, and a flagged fallback in place of a silent drop.
- **`prompts/beverage_planner.md`:** rules for what each kind of agreed change does to a cup, and for milk. Its examples are made up.
- **`eval.py`:** saves every reply, compares with the golden for free, uses the judge only on differences, and stops at a cost limit.
- The downstream handoff `[{code, attach_to}]` is unchanged. The other output fields are different, so anything
  that reads the old `reasoning` or `milk_decision` needs an update.

## What still differs from the golden

Six cases in the final run (`eval_logs/final.json`) are neither identical nor accepted by the judge.

- **The golden looks doubtful (004, 031, 065).** 004 keeps a tea the patient agreed to replace. 031 gives no tea to a patient who
  drinks 2-3 cups, while the near-identical 001 does. 065 places tea 3.5 hours before sleep, against the 4-hour rule.
- **Debatable (017, 056, 076).** 017 has contradictory input: the sugar change is listed as agreed and as refused. The golden also adds a milk
  that the routine mentions only as "sometimes". 056 differs in which meal gets the milk, and the judge misread a refused change as agreed.
  076 agreed "milk or a handful of nuts": the golden takes milk, the output does not.
- **Regressions against the original:** 056 and 076. For 076 the output is the same as the original's (no drink); the judge accepted it
  then and rejected it now.
- Nothing is hard-coded for these cases, and I did not tune further to match goldens that look wrong.
- The judge is not consistent, as 076 shows, and can be lenient. The 87 identical answers are the firmer number.
- Goldens 023 (two drinks on one meal) and 030 (milk on a non-milk meal) also break the written rules.

## Limits of these numbers

- I tuned the prompt on these 100 cases with the goldens visible, so expect somewhat lower quality on new patients. The fifteen made-up edge
  cases all passed, five of them on agreed changes in new wording, but fifteen is a small check.
- The original failed less here than in production, where about 5% of runs exhausted all attempts.
- The final version has four full runs, with 85 to 87 identical. The earlier v6 gave 83 in all four of its runs, so the gain is small but held in every run.
- Four final runs with no exhausted case do not prove a zero failure rate.
- Latency depends on which OpenRouter provider answers. Over all judged runs of the new versions p95 was 1.2 to 2.5 s.
- The original ran in two batches (40 and 60 cases), and the judge is itself a model.

## Recommendations

1. Release behind a flag, and alert on `fallback`, `refusals` and `adjustments`.
2. Fix the empty cup table upstream. The code here only works around it.
3. Pass wake time, sleep time and limits as fields. The code now reads them from the prompt text.
4. Confirm `TEA_PLAIN_SUGAR` with the owners of the downstream steps. A golden uses it, but the original list did not have it, so I added it.
5. Agree a rule for "reduce sugar". I treat any agreed reduction as no sugar. Most goldens do too, but 024 and 027 do not.
6. The prompts hold health data. Restrict OpenRouter to providers that do not store or train on it before production use.
7. Have a dietitian review the doubtful goldens before using them to tune further.

## Run it

```bash
python test_beverage.py          # offline checks, no API calls
python edge_cases.py             # fifteen unseen patients, live
python eval.py                   # 100 cases with the judge, about $0.025
python eval.py --v0 --sample 40 --max-cost 0.13   # the original planner, about $0.11
```

`baseline_v0/` is the original planner with only cost tracking added. New OpenRouter spend for this work was about $0.52, including the reruns.
