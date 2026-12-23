# Scoring

All rules live in `opsec_audit/scoring.py` and are pure functions of the answers.

## Risk per answer

| Answer | Risk | Meaning |
|---|---:|---|
| Yes | 0 | The control is in place |
| Partly | 0.5 | It covers some cases |
| No | 1 | It is missing |
| N/A | - | Left out of the calculation |

## Score

Each question has a weight from 1 (helpful) to 5 (critical). The selected profile multiplies the weights of the areas that matter most to it.

```
score = 100 × (1 − Σ(weight × risk) ÷ Σ(weight))
```

Only answered questions are counted, so an unfinished checklist still gives a score. Below 60% completion the result is marked **provisional**.

Example: "unique passwords" (weight 5) answered *Partly* and "password manager" (weight 4) answered *Yes* gives `100 × (1 − 2.5 ÷ 9) = 72`.

## Critical cap

Answering *No* to any question with weight 5 limits the overall score to 69. Good habits elsewhere do not make up for, say, having no second factor on your main mailbox.

## Risk levels

| Score | Level |
|---:|---|
| 85 to 100 | Low |
| 70 to 84 | Moderate |
| 45 to 69 | High |
| 0 to 44 | Severe |

## Combined risks

An entry in `attack_paths` matches when every question in `all` is weak (*Partly* or *No*) and, if `any` is not empty, at least one question in `any` is weak too.

## Recommendation order

Impact is `weight × risk × profile emphasis`. Recommendations are sorted by impact, then by the shortest time needed.

| Impact | Priority |
|---:|---|
| 3.5 and above | Do first |
| 2 to 3.4 | Do next |
| Below 2 | When you can |

The weights are informed judgement, not a statistical model. Use the score to compare your own results over time.
