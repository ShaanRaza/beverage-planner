# How the beverage planner makes decisions

The beverage planner is a step that uses an LLM to interpret drink habits and agreed changes. The model selects a decision for each tea or coffee cup and makes a separate plain-milk decision. Python turns those decisions into a list of drink codes and existing meal IDs.

## What the model receives

```mermaid
flowchart LR
    Rules["System prompt<br/>General beverage rules"] --> Runner["runner.py"]
    Case["User prompt<br/>One synthetic case"] --> Runner
    Schema["JSON schema<br/>Allowed fields and values"] --> Runner
    Runner --> Model["Planner LLM"]
    Model --> Reply["JSON decisions"]
```

| Input | What it contains |
| --- | --- |
| **System prompt** | [`prompts/beverage_planner.md`](../prompts/beverage_planner.md) defines the task, cup and milk rules, output format, and worked examples. [`runner.py`](../runner.py) sends it as the `system` message. |
| **User prompt** | The case-specific text in [`data/cases.json`](../data/cases.json) contains the habit, agreed changes, usual times, meal recall, dietary preferences, and existing meals. Python appends a list of named cups and their current codes before sending it as the `user` message. |
| **JSON schema** | [`beverage_validator.py`](../beverage_validator.py) builds the permitted keys and values for this case. A two-cup case gets two named cup fields. |

The evaluator's expected answer, `golden_output`, stays with the evaluator while the planner works.

## How the prompt chooses a drink code

Read the habit first, then apply the changes the patient agreed to. The *current code* is Python's reading of the drink description. The model decides whether to keep it, change it, or drop that cup.

| Case says | Example cup decision |
| --- | --- |
| Milk tea with sugar, and no agreed change | Keep it as `TEA_MILK_SUGAR`. |
| The patient agrees to reduce sugar in that milk tea | Choose `TEA_MILK_NO_SUGAR`. The prompt maps agreed sugar reductions to the no-sugar version. |
| The patient agrees to drop one specific cup | Put `"drop"` in that cup's field and handle each remaining cup separately. |
| A proposed swap was refused | Keep the existing drink unless another change applies. |
| One cup was replaced by lemon water | Mark that cup `"drop"`. Water is outside this planner's drink catalog. |

The prompt gives more specific rules for alternatives such as plain tea or herbal tea. The schema also narrows the legal choices. For example, when the case explicitly requires no sugar in any tea or coffee, sugared drink codes are omitted from the options.

## How it decides on plain milk

Milk inside milk tea is covered by the tea code. The plain-milk decision covers a separate serving, such as a glass of cow milk before bed.

1. Read the meal recall and dietary preferences. The prompt excludes plain milk for vegan or dairy-excluded routines.
2. Look for a standalone milk habit. A glass of milk beside toast can count. Milk mixed into cereal or tea is recorded as part of that food or drink.
3. If there is no standalone habit, the prompt can consider a qualifying weight-gain or muscle-building goal with a bedtime or late-night slot, or an unconditional daily glass the patient agreed to.
4. Pick an eligible `milk_meal` and a `milk_code`. The prompt uses `COW_MILK` when cow or full-fat milk is mentioned and otherwise uses `TONED_MILK`. If there is no plain milk placement, use `milk_meal: "none"` and the required placeholder `milk_code: "TONED_MILK"`.

Synthetic `case_011` shows both kinds of milk. Its expected plan has milk tea at `meal_2` and a separate glass of cow milk at `meal_6`.

## Follow synthetic case_014

The case has two sweet milk teas, one at 08:00 and one at 17:00. The patient agreed to stop the evening tea. Breakfast is `meal_2`, and the evening snack is `meal_5`.

An illustrative model reply is:

```json
{
  "changes": "The patient agreed to stop the evening tea. Keep the morning tea unchanged.",
  "milk": "No standalone milk habit.",
  "08:00 tea": "TEA_MILK_SUGAR",
  "17:00 tea": "drop",
  "milk_meal": "none",
  "milk_code": "TONED_MILK"
}
```

The two notes are short model-written summaries. They are useful while inspecting a reply. After validation, Python matches the morning tea to the 08:00 breakfast slot and returns this handoff:

```json
[
  {"code": "TEA_MILK_SUGAR", "attach_to": "meal_2"}
]
```

The handoff is the small list another program could use to add drinks to a chart. The actual chart builder is outside this project.

[Runner and retries](runner.md) · [Validation and placement](validation.md) · [Evaluation and scoring](evaluator.md)
