# Beverage planner iterations

The [agent log](agent_log.md) supplies context for the experiments and decisions. The linked evaluation files are the source for run labels, sample sizes, and measured results. All full runs used the same 100-case benchmark, including 21 production failure cases and 79 regression cases. Prompt snapshots are in [eval_logs/prompts](eval_logs/prompts/).

**Baseline to final, 100 cases:** first-attempt passes rose from **93 to 100**, exhausted runs fell from **1 to 0**, and p95 dropped from **96.860 s to 1.643 s**. Exact matches rose from **71 to 87**, and exact or judge-accepted cases rose from **79 to 94**. The final run used zero retries and zero fallbacks. Three later reruns of the same version are listed below.

## Saved runs

- **First attempt** counts model replies that passed the contract on attempt one. **Exhausted** counts runs that ended without a valid model reply. A fallback can still produce a plan.
- **Exact** compares the final drink codes and meal IDs with the reference. **Quality pass** includes exact matches and differences accepted by the judge. An em dash means the judge was skipped for differences.
- The table reports planner latency, including retries, and excludes the judge’s runtime. p95 is taken from the saved summary. p99 is recalculated from the case timings using nearest rank, so it equals the maximum for samples under 100 cases here.

| Run | Cases | First attempt | Exhausted | Fallbacks | p50 | p95 | p99 | Max | Tokens/case | Exact | Quality pass |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [v0 original](eval_logs/v0.json) | 100 | 93 | 1 | 0 | 13.450 s | 96.860 s | 163.642 s | 190.215 s | 5,327.9 | 71 | 79 |
| [v1 combined changes](eval_logs/v1.json) | 40 | 40 | 0 | 0 | 1.053 s | 2.825 s | 3.580 s | 3.580 s | 80.9 | 27 | — |
| [v2 agreed changes](eval_logs/v2.json) | 100 | 100 | 0 | 0 | 0.899 s | 1.196 s | 1.951 s | 2.119 s | 78.5 | 74 | — |
| [v3 decision notes](eval_logs/v3.json) | 100 | 100 | 0 | 0 | 0.889 s | 1.329 s | 1.607 s | 1.612 s | 86.3 | 79 | — |
| [v4 untimed placement suggestions](eval_logs/v4.json) | 100 | 100 | 0 | 0 | 0.843 s | 1.208 s | 2.308 s | 2.397 s | 83.6 | 76 | — |
| [v5 scoped suggestions](eval_logs/v5.json) | 100 | 100 | 0 | 0 | 0.890 s | 1.420 s | 2.040 s | 2.050 s | 84.0 | 78 | 87 |
| [v6 first run](eval_logs/v6.json) | 100 | 100 | 0 | 0 | 0.896 s | 1.409 s | 1.550 s | 1.556 s | 83.5 | 83 | 91 |
| [v6 repeat 1](eval_logs/v6_repeat1.json) | 100 | 100 | 0 | 0 | 0.874 s | 1.341 s | 1.555 s | 1.633 s | 84.2 | 83 | — |
| [v6 repeat 2](eval_logs/v6_repeat2.json) | 100 | 100 | 0 | 0 | 0.891 s | 1.569 s | 2.052 s | 2.122 s | 84.6 | 83 | — |
| [v6 final comparison](eval_logs/v6_final_run.json) | 100 | 100 | 0 | 0 | 0.965 s | 1.843 s | 1.955 s | 2.129 s | 85.1 | 83 | 92 |
| [v6 low reasoning, rejected](eval_logs/v6_reasoning_low.json) | 40 | 16 | 24 | 24 | 8.002 s | 8.041 s | 8.041 s | 8.041 s | 390.2 | 25 | 27 |
| [v7 extra example, rejected](eval_logs/v7.json) | 100 | 100 | 0 | 0 | 0.890 s | 1.287 s | 2.010 s | 2.067 s | 86.5 | 77 | 88 |
| [v8 per-cup decisions](eval_logs/v8.json) | 100 | 100 | 0 | 0 | 0.903 s | 2.115 s | 2.474 s | 2.533 s | 79.2 | 82 | 88 |
| [v9 targeted check](eval_logs/v9_targeted.json) | 15 | 15 | 0 | 0 | 1.095 s | 2.300 s | 2.300 s | 2.300 s | 110.4 | 10 | — |
| [v9 final](eval_logs/final.json) | 100 | 100 | 0 | 0 | 0.884 s | 1.643 s | 2.046 s | 2.164 s | 80.2 | 87 | 94 |
| [v9 rerun 1](eval_logs/v9_rerun1.json) | 100 | 100 | 0 | 0 | 0.846 s | 2.536 s | 2.833 s | 2.864 s | 80.1 | 87 | 95 |
| [v9 rerun 2](eval_logs/v9_rerun2.json) | 100 | 100 | 0 | 0 | 0.786 s | 1.173 s | 1.264 s | 1.787 s | 80.9 | 85 | 94 |
| [v9 rerun 3](eval_logs/v9_rerun3.json) | 100 | 99 | 0 | 0 | 0.780 s | 2.174 s | 3.559 s | 6.576 s | 80.6 | 85 | 95 |

## v0 · Establish the baseline

- The first smoke test hit an OpenRouter credit error. The [funded 10-case smoke test](eval_logs/v0_smoke10_funded.txt) passed 8/10 on the first try, had a p95 of 89.449 s, and scored 2/10 under the starter judge. The full baseline uses the later beverage-placement grading approach.
- The full baseline recorded 11 refusals, all involving required cup labels. A cup had to appear even if its placement was `not_given`. Production records also include duplicate-meal refusals. The runner retried with the same instructions.
- 63/100 runs exceeded eight seconds. The original client timeout did not enforce an eight-second total deadline. The model averaged 5,327.9 completion tokens per case with default reasoning enabled.

## v1 · Change the schema, reasoning setting, and deadlines together

- Use one structured field per host meal, with the permitted drink codes as values. This removes cup-label bookkeeping from the model response and represents at most one drink per meal. Disable model reasoning, bound output length, enforce four seconds per attempt and eight seconds total, and flag a deterministic fallback if no valid model reply arrives.
- The same 40 cases went from **35/40 to 40/40** first-attempt passes and from **96.860 s to 2.825 s** p95. Exact matches stayed at **27/40** and the v1 subset skipped the judge. The changes were bundled, so the experiment cannot attribute a measured gain to any one change. Milk competing with tea and changes that apply to a single cup remained issues.

## v2 to v5 · Refine the decisions and placement instructions

- **v2:** Add explicit rules for replacing one cup, reducing sugar, and handling milk that competes with another drink. This is the first saved 100-case run after v1. It reached 74 exact matches. Untimed cups and some standalone milk habits remained misses.
- **v3:** Ask the model to quote agreed changes and identify standalone milk, and give it a short list of eligible meals. Exact matches rose from 74 to 79. Case 089 began counting milk served with fruit as a drink.
- **v4:** Suggest concrete placements for untimed cups. Cases 039, 080, and 098 became exact, but six other cases lost exact matches, including timed cases 042, 062, 086, and 088. The net score fell to 76.
- **v5:** Supply placement suggestions only when untimed cups are present. Exact matches rose to 78 and 87 passed the quality check. Cases 042, 062, and 086 recovered. Case 001 lost its tea placement amid contradictory input about whether the patient drinks tea.

## v6 · Handle conflicting input and check repeatability

- Correct the contradictory no-tea sentence when the habit description says the patient drinks tea or coffee and the cup table is empty. Refine the instructions for sugar changes that apply to one cup and for milk consumed as food. The first v6 run reached 83 exact matches and 91 quality passes.
- All four saved full v6 runs reached **83/100 exact** and **100/100 first-attempt passes**. The same placements appeared on 95/100 cases across the first run and its two repeats. The first and final comparison runs were judged, at 91 and 92 passes respectively. The [v6 edge-case run](eval_logs/edge_cases_v6.txt) passed **10/10** constructed cases.
- **Low reasoning, rejected:** Only 16/40 cases returned a valid first reply. The other 24 ended without a valid model reply and used fallback, with p95 at 8.041 s. Quality passed on 27/40, including accepted fallback outputs, so that score does not imply 27 valid model replies.

## v7 · Try another worked example, then revert

One additional prompt example took exact matches from 83 in v6 to 77 in v7. Case 088 became exact and seven cases lost exact matches. Quality passes fell from 91 to 88 against the first v6 run. The extra example was dropped.

## v8 · Move placement into Python

Require a key for each patient cup, have the LLM decide what to keep, drop, or change, and let Python assign the kept drinks to meals. This separates interpretation from the placement rules. Cases 009, 010, and 029 gained exact matches versus the first v6 run. Cases 013, 041, 043, and 047 lost exact matches. Overall, v8 scored **82 exact and 88 quality passes**, below v6.

## v9 · Refine per-cup rules and select the final version

- Show the model each cup’s current code. Clarify when “water or herbal tea” replaces a cup, how “unsweetened tea” applies to the existing drink, and when milk mentioned alongside food counts as a separate drink.
- The 15-case targeted run reached **10/15 exact** with the judge skipped. The full final run reached **87/100 exact**, **94/100 quality passes**, and **2.046 s p99**. The [constructed edge-case run](eval_logs/edge_cases_v9.txt) passed **15/15**.
- Against the first v6 full run, exact matches gained cases **006, 009, 010, 029, and 088** and lost **016**. Against the [last judged v6 run](eval_logs/v6_final_run.json), quality passes gained **006, 009, 010, and 088** and lost **017 and 076**, moving from 92 to 94. Case 076 produced the same empty placement list in both runs, with a different judge verdict.
- The six final quality failures are **004, 017, 031, 056, 065, and 076**. The [report](report.md) describes the reference and interpretation issues. Thirteen cases were non-exact, and the judge accepted seven of them.

| Benchmark split | v0 exact | v9 exact | v0 quality pass | v9 quality pass |
|---|---:|---:|---:|---:|
| Production failures | 12/21 | 18/21 | 13/21 | 19/21 |
| Regression cases | 59/79 | 69/79 | 66/79 | 75/79 |

## Limits of the comparison

The saved [v9.json](eval_logs/v9.json) and [final.json](eval_logs/final.json) are the same run. With the three reruns on 25 December, v9 has **four distinct full runs**: 100, 100, 100 and 99 valid on the first attempt, 85 to 87 exact and 94 to 95 quality passes. The one retry was a timeout on case 006 in rerun 3. Placements were the same in all four runs for 96/100 cases; 006, 032, 056 and 099 varied. The same 100 cases were used to tune the changes, and the 15 constructed cases give only a small additional check.
