# JSON parsing, validation, and placement

A model response moves through three stages:

```mermaid
flowchart LR
    Text["Model response text"] --> Parse["json.loads<br/>Can Python read it?"]
    Parse --> Contract["contract_problems<br/>Are the decisions allowed?"]
    Contract --> Place["assign_cups and place_beverages<br/>Where do the drinks go?"]
    Place --> Handoff["Final drink code and meal ID pairs"]
```

## 1. Parse the JSON

The runner reads the first answer's message text from the API. `json.loads()` turns valid JSON text into Python data.

| Value passed to `json.loads()` | What happens |
| --- | --- |
| `'{"tea": "drop"}'` | Valid text parses into a Python dictionary. |
| `'{"tea": "drop"'` | Text is missing its closing brace, so it raises `JSONDecodeError`. |
| `{"tea": "drop"}` | This is already a Python dictionary, so trying to parse it as text raises `TypeError`. |
| `'["drop"]'` | Valid JSON parses into a list. The next stage rejects it because the top-level reply must be an object. |

## 2. Validate the decisions

The schema is the form sent to the model. The Python contract check reads the completed form. For a JSON object with **N tea or coffee cups**, `contract_problems()` checks:

- **One top-level check** that the reply is an object.
- **N cup checks** that each required cup has an allowed drink code or `drop`.
- **Two milk checks** for the eligible meal or `none`, and for an allowed milk code.

For synthetic `case_014`, that's **five checks**: one object check, two cup checks, and two milk checks. When the reply isn't an object, the function returns immediately. The request schema also requires two short string notes and forbids extra properties. The Python validator focuses on decision fields and does not independently enforce those note and extra-property rules.

### How this differs from the earlier validator

The earlier model output was a list of beverage rows. The model had to copy cup labels and pick meal IDs, so Python checked twelve kinds of errors in that list:

| Number of rules | What the earlier validator could reject |
| ---: | --- |
| 3 | Missing beverage field, a beverage field that wasn't a list, or rows missing required fields. |
| 4 | Unknown drink kind, unknown code, unknown meal ID, or milk assigned to an ineligible meal. |
| 5 | Cup labels that didn't occur exactly once, tea or coffee using a milk code, more than one milk row, milk using a tea or coffee code, or two placed drinks sharing a meal. |

Both versions use the actual case. The design change is that Python now gives the model **one required decision field per cup**, then places tea and coffee in existing meal slots itself. A duplicate placement is prevented by the placement code rather than rejected after an LLM tries to assign both drinks.

A refusal is also different from a validator exception. The earlier validator could return `unknown code` for a string like `"BANANA_MILK"`. A list such as `["COW_MILK"]` instead caused a `TypeError` during its set lookup. The current decision check compares values with a list of allowed strings, so it can reject that list value normally.

## 3. Assign the drinks and prepare the handoff

1. Reserve the selected milk slot, if any, and work with the meals already in the case.
2. Put timed cups as near as possible to their usual times, distribute untimed cups across available meals, and then try remaining timed cups in free slots. The code checks slot eligibility, occupancy, and the cup limit.
3. Apply final rules such as two-hour spacing between tea or coffee cups. When this drops a cup, it can leave a note in `adjustments` rather than triggering a model retry.
4. Return the placed drinks sorted by meal ID and drink code. A handoff row contains only `code` and `attach_to`.

An exception while building the handoff occurs **after** the model retry loop. A valid reply and a successfully delivered plan are separate stages.

[Planner walkthrough](planner.md) · [Runner and retry loop](runner.md) · [Failure modes](failure-modes.md)
