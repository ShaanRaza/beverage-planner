# Runner, model calls, and retries

[`runner.py`](../runner.py) is Python code that runs one case. It prepares a request, calls the planner LLM, validates the reply, and returns a `RunResult`. [`eval.py`](../eval.py) runs many cases.

## Read the code in order

| Where to look | What happens |
| --- | --- |
| `make_client()` | Checks for the OpenRouter key and creates the client with SDK retries disabled. |
| Start of `run_case()` | Rejects a missing, blank, or non-string `case_id` with a clear error and zero attempts. For a valid ID, starts the timer and prepares the prompt and case-specific schema. |
| Attempt loop | Sends the request, gets the first response choice, parses its text with `json.loads()`, and asks the validator for any refusal reasons. |
| After the loop | Uses the accepted reply or builds a flagged fallback, assigns the drinks to meals, and returns placements plus metrics. |

The model receives the same prepared request on each attempt. Refusals are saved locally and are not appended to the next model message.

## When does the next attempt start?

An **attempt** is one trip through the model-call loop. A **retry** is any attempt after the first one.

| | Current runner | Earlier runner discussed in the walkthrough |
| --- | --- | --- |
| Maximum attempts | Three total. A run can stop earlier when the budget runs out. | Three total. |
| Wait between retries | No fixed sleep. The next attempt can start once a failed attempt returns control. | Waited **0.5 s** after the first retryable failure and **1.0 s** after the second. |
| What triggers a retry | A returned validation issue or an exception in the request, response extraction, JSON parsing, or contract check. | A `BeverageValidationError` or Python's built-in `TimeoutError`. |
| Time limit | Waits up to four seconds per attempt, clipped to the remaining eight-second budget. Stops starting attempts when less than 0.5 seconds is left. | The HTTP client had a timeout, but the runner did not enforce an eight-second total deadline. |

The earlier **1.5 seconds** was the combined waiting time before attempt three. It excluded the time spent waiting for both model replies.

```mermaid
flowchart LR
    A["Older flow: attempt 1 fails"] --> B["Wait 0.5 seconds"]
    B --> C["Attempt 2 fails"] --> D["Wait 1.0 second"] --> E["Attempt 3"]
```

In the current runner, if an attempt fails after 300 milliseconds and enough time remains, attempt two can start around then. If the first attempt uses the full four-second wait, the second attempt has at most about four seconds left. The wait timeout returns control to Python. It does not cancel a request already running in a worker thread.

## What the runner returns

- **`attempts` and `refusals`** explain how many times it tried and why individual attempts were rejected.
- **`parsed` and `placed_beverages`** are two different views. The first holds the decision object used by Python. The second holds the final drink codes and meal IDs the rest of the app can consume.
- **`fallback`** flags a plan assembled from the cup table after no model reply passed. A fallback tries to preserve the cups it can place and doesn't interpret all agreed changes or add plain milk.
- **`latency_ms`** measures the current runner from case preparation through placement, including the time spent on failed attempts. It excludes the optional judge call.

[Planner inputs and output](planner.md) · [Failure modes](failure-modes.md) · [Evaluation and timing metrics](evaluator.md)
