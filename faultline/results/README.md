# Reading the results

[metrics.json](metrics.json) records fixed training parameters, partition sizes, the validation-selected cutoffs, validation and test metrics, failure-mode coverage and the default 0.5 comparison. All counts are for a single ordered split.

[predictions.csv](predictions.csv) contains the 2,000 held-out IDs, binary target, nine-decimal score and selected alert decision for the model with derived features. A score equal to the threshold triggers an alert. The UI multiplies scores by 100 and rounds only for display. The preset uses the original threshold.

The CSV is adapted from the [AI4I 2020 Predictive Maintenance Dataset](https://doi.org/10.24432/C5HS5C), UCI Machine Learning Repository, 2020, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The scores and decisions were added by FaultLine. The original labels were retained.

## Why the two cutoffs differ

| Cutoff on 0–1 scale | True positives | False positives | Misses | Precision | Recall | F2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Validation F2, 0.045294999 | 30 | 24 | 9 | 55.56% | 76.92% | 0.714 |
| Fixed 0.5 | 28 | 1 | 11 | 96.55% | 71.79% | 0.757 |

The validation choice recovered two more failures at a cost of 23 extra false alarms. The fixed cutoff had better test F2. The app keeps the validation choice as its starting point to preserve the original evaluation protocol.

## Where the model failed

Failure flags are audit fields. A record can carry more than one flag or none. The following rows overlap, so their counts cannot be added to obtain total failures.

| Flag among positive cases | Present | Detected | Missed |
| --- | ---: | ---: | ---: |
| Tool wear | 10 | 2 | 8 |
| Power | 10 | 10 | 0 |
| Overstrain | 21 | 21 | 0 |
| Heat dissipation | 0 | — | — |
| Random | 0 | — | — |
| No listed flag | 2 | 1 | 1 |

Example #8691 is a tool-wear miss. #9497 is a high-scoring negative that remains a false alarm even at the fixed 0.5 cutoff. The dashboard lets you load both. The test segment contains only 39 positives. A single additional detection changes recall by about 2.56 percentage points. Performance on missing failure modes and real equipment remains unknown.
