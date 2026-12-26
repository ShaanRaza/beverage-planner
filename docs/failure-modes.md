# Where a case or batch can fail

A **case failure** is a result the evaluator can record. A **batch error** is an exception that can interrupt the evaluator before it prints the scorecard. This page follows the order in which the code runs.

| Stage | What can go wrong | What the current code does |
| --- | --- | --- |
| **Startup** | A dependency is missing, or the OpenRouter key is empty. | Imports or client setup can fail before the planner runs. |
| **Dataset load** | The file is missing or contains invalid JSON. | The evaluator raises before starting its worker pool. An empty selection reaches the explicit `no cases ran` exit. |
| **Case preparation** | The case ID is missing, or the planner cannot read the prompt or prepare the input fields. | Missing or invalid IDs return a failed result with zero attempts. Other preparation errors can escape because this work happens before the attempt loop. |
| **Model request** | The API rejects the request, a model call times out, or no response choice is present. | The runner records the error and can retry while attempts and time remain. |
| **JSON parsing** | The response contains invalid JSON, no message text, or an unexpected content type. | The runner records the parsing or response exception as an attempt refusal. |
| **Contract validation** | A cup is missing, a drink code is unknown, or the requested milk meal is ineligible. | The validator returns a reason. The runner tries again if it's within budget. |
| **Retry budget exhausted** | No attempt returned a valid reply before the time or attempt limit. | The runner builds a flagged fallback. The evaluator tracks it separately from valid model replies. |
| **Downstream handoff** | Assigning drinks to meals or formatting the final placements throws an exception. | This happens after the retry loop. The error can escape the current `run_case()` because the attempt handler only covers the request, parsing, and validation. |
| **Quality grading** | A valid plan differs from the reference, or the judge API returns an error. | A judge can grade a response `fail`. Judge API and parsing exceptions are recorded as `error` verdicts. |
| **Worker results and output** | A worker raises outside the code that catches errors, or the output file can't be written. | The benchmark can stop before it finishes or saves the scorecard. |

## How one case can stop a whole batch

Imagine three cases running in parallel:

1. The first case receives a `pass`.
2. The second case receives a `fail` because the plan uses the wrong sugar option. That's a completed result.
3. The third case throws a `KeyError` because its `host_meals` field is missing. The worker never returns a result for the case.

`pool.map()` passes that exception back when the evaluator collects the results. This code still has no general handler around each worker result, so the benchmark can stop even if the first two cases finished. A missing **case ID** has an explicit guard and is reported as an input failure. A missing **host meals field** can still raise during case preparation.

## What changed since the earlier implementation

- **Runner:** The earlier retry decorator only retried validation failures and Python's built-in timeout exception. An empty response choice list or an unexpected validator exception could fail the run immediately. The current attempt handler records those exceptions as refusals and can retry.
- **Handoff:** The earlier runner extracted the placed beverages after its retry function returned. Its outer error handler could return a failed result without placements if extraction failed. Both designs place handoff work after the model retry loop.
- **Judge:** The earlier evaluator skipped the judge when there was no parsed planner reply. It treated malformed judge JSON as a failed grade, while uncaught judge API or malformed-response errors could halt the batch. The current judge records exceptions as `error`.
- **Empty benchmark:** The earlier evaluator divided by the number of cases while printing percentages. With no cases, that meant division by zero. The current evaluator exits with `no cases ran` before calculating the summary.

## Where to look first

- **Zero attempts and an input error:** Read `case_id` and the case fields.
- **Retries or fallback:** Read the per-case `refusals`, then check the [runner](runner.md) and [validator](validation.md).
- **Valid reply with a quality fail:** Compare `golden`, `placed_beverages`, and the judge's `reason`.
- **No scorecard:** Read the traceback first. Look at file loading, case preparation, handoff, or an escaping worker error.

[Architecture overview](architecture.md) · [Evaluator and scorecard](evaluator.md)
