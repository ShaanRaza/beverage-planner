# Architecture

The planner accepts a case with a `case_id`, a drink routine in `user_prompt`, the cup labels in `patient_cups`, and existing `host_meals`. Each meal has an ID, a slot, a time, and a flag for whether plain milk can be attached. The model receives the case-specific prompt and JSON schema. The benchmark’s expected output stays with the evaluator.

## Request lifecycle

```mermaid
flowchart TD
    Start["Case"] --> ID{"Case ID present?"}
    ID -->|No| Invalid["Return input error with zero attempts"]
    ID -->|Yes| Schema["Build allowed decisions for this case"]
    Schema --> Model["Send one request to OpenRouter"]
    Model --> Valid{"Reply parses and passes validation?"}
    Valid -->|Yes| Place["Assign drinks to existing meals"]
    Valid -->|No| More{"Time and attempts remaining?"}
    More -->|Yes| Model
    More -->|No| Fallback["Build and flag a fallback plan"]
    Fallback --> Place
    Place --> Handoff["Return beverage codes and meal IDs"]
```

The runner allows up to three attempts and caps each wait at four seconds within an eight-second request budget. A timed-out request may continue in its worker thread after the runner stops waiting. The fallback uses the available cup data and is flagged for review.

## Evaluation

```mermaid
flowchart LR
    Cases["Synthetic cases"] --> Planner["Run planner"]
    Cases --> Expected["Expected placements"]
    Planner --> Compare["Compare drink codes and meal IDs"]
    Expected --> Compare
    Compare -->|Exact match| Metrics["Benchmark results"]
    Compare -->|Valid difference| Judge["Optional LLM judge"]
    Compare -->|Input or output failure| Metrics
    Judge --> Metrics
```

The reference placements support repeatable checks on a small set of synthetic inputs. An exact match compares the placed drink codes and meal IDs. The optional judge reviews differences separately, and per-case JSON output records its verdict to help with debugging.

[Study notes by component](../README.md#study-notes)
