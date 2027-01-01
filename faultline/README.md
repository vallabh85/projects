# FaultLine

[![FaultLine checks](https://github.com/vallabh85/projects/actions/workflows/faultline.yml/badge.svg?branch=main)](https://github.com/vallabh85/projects/actions/workflows/faultline.yml)

**Can better sensor features reduce false alarms without missing more failures?**

On 2,000 synthetic test observations, two boosted tree models each detected 30 of 39 failures. Adding three derived measurements reduced false alarms from **43 to 24**. FaultLine lets you inspect those predictions, change the threshold and see how each input contributes to a score.

**[Download the offline demo](https://github.com/vallabh85/projects/raw/refs/heads/main/faultline/FaultLine.html)** · [Results](results/) · [Mobile preview](docs/mobile.png) · [Interview guide](docs/interview.md)

![The FaultLine simulator inspecting a medium-grade product at 1,325 rpm](docs/simulator.png)

## Try the demo

Download [FaultLine.html](FaultLine.html) using GitHub’s **Download raw file** button and open it in a browser. The file includes the model and test cases. You can disconnect from the internet. No Python installation or API key is needed to use it.

1. On **Simulator**, move the torque slider for record #8847. The displayed ground truth disappears because the edited combination has no recorded outcome.
2. Load #8691 for a case the model missed at the validation cutoff. Look at the tool-wear reading and the input contributions.
3. Switch to **Evaluation** and choose **50-point baseline**. Notice the change in false alarms and missed failures.
4. Select a count to open a matching test record. Repeating this cycles through the corresponding group.

The model classifies a failure at the **current observation**. The dataset has no confirmed failure horizon. The score is on a 0–100 scale and is uncalibrated. This is an educational benchmark, unsuitable for equipment control or maintenance decisions.

## Experiment

The [UCI AI4I dataset](data/) contains 10,000 synthetic records. FaultLine preserves row order and reserves the last 2,000 for testing. The first 6,000 train the estimators. The middle 2,000 determine one threshold per learned model by maximizing F2, with exact ties going to the higher threshold. F2 gives recall more weight than precision.

| Model | Average precision | Precision | Recall | False alarms | Misses |
| --- | ---: | ---: | ---: | ---: | ---: |
| Constant all-clear | 0.0195 | — | 0.0% | 0 | 39 |
| Logistic regression | 0.4029 | 52.9% | 23.1% | 8 | 30 |
| Boosted trees, original inputs | 0.7147 | 41.1% | 76.9% | 43 | 9 |
| **Boosted trees, derived inputs** | **0.8199** | **55.6%** | **76.9%** | **24** | **9** |

[Reproduced on GitHub Actions](https://github.com/vallabh85/projects/actions/runs/53120919986) · [Experiment code](src/experiment.py)

**Why average precision?** Only 1.95% of the test records are positive. Predicting normal every time gives 98.05% accuracy while missing all 39 failures. Average precision measures how well the model ranks positives across the threshold range. The all-clear rule makes no positive predictions, so its precision is undefined. The machine-readable metrics use zero in this case.

**Which inputs helped?** Both tree models use 100 depth-three trees with the same learning rate, seed and minimum leaf size. The second adds the process-to-air temperature difference, mechanical power in watts and torque multiplied by tool wear. These quantities use only measurements available at scoring time. The simulation itself uses related physical relationships, so the improvement may be benchmark-specific.

**What went wrong?** Eight of the nine misses carry the tool-wear flag. Two failure modes are absent among test positives. The validation cutoff caught two more failures than a fixed 0.5 cutoff, at the cost of 23 extra false alarms. The fixed cutoff actually achieved a higher test F2. See the [error analysis](results/README.md), [metrics](results/metrics.json) and [per-record scores](results/predictions.csv).

![Threshold simulator and model comparison for the held-out observations](docs/evaluation.png)

## Design

```mermaid
flowchart TD
    A[Checked UCI data] --> B[Ordered split]
    B --> C[Train models]
    B --> D[Validation scores]
    C --> D
    D --> E[Freeze thresholds]
    B --> F[Held-out observations]
    E --> G[Evaluate]
    F --> G
    C --> H[Export boosted trees]
    G --> I[Offline simulator]
    H --> I
```

- **Leakage controls.** [Input selection](src/data.py) excludes identifiers, target and all five failure flags. Only the post-prediction audit reads the flags. A regression test flips all test labels and checks that predictions and validation cutoffs stay unchanged.
- **Portable inference.** [Python](src/experiment.py) exports split indices, thresholds, leaf contributions and the base log-odds as numbers. [JavaScript](web/engine.js) reproduces scikit-learn’s float32 split comparisons. The browser receives just six inputs for scoring.
- **Local explanations.** For each case the simulator scores all 64 combinations of actual and reference inputs. Exact Shapley values distribute the score difference among the six inputs. The reference is a typical training observation chosen without labels. Contributions depend on that reference and may involve unrealistic combinations. They cannot identify physical causes.
- **Reproducibility.** The download script verifies the source checksum. GitHub Actions retrains the models and compares the published metrics and per-row predictions. It also runs 13 Python tests, five JavaScript tests and offline browser checks at desktop and phone widths.

## Rebuild from source

Use Python 3.12 and Node.js 24. Run the following commands in a fresh virtual environment.

```sh
git clone https://github.com/vallabh85/projects.git
cd projects/faultline
python -m pip install -r requirements.txt
python tools/fetch_data.py
python -m src.build
python -m unittest discover -s tests -v
node --test tests/engine.test.cjs
```

To keep an existing report untouched, use `python -m src.build --out build/reproduced`. Edit files under [web](web/) and [src](src/) and rebuild the HTML. The bundled file is generated.

Run the optional browser checks with the same setup as [continuous integration](../.github/workflows/faultline.yml).

```sh
python -m pip install playwright==1.57.0
python -m playwright install chromium --only-shell
python tests/browser.py
```

## Limits and attribution

The ordered split is a stress test on one simulated sequence. Row IDs do not establish time or machine identity. A forecasting study would require timestamped asset histories, explicit failure windows and evaluation on new machines. With only 39 positive test examples, the results are sensitive to a few observations.

This project adapts the **[AI4I 2020 Predictive Maintenance Dataset](https://doi.org/10.24432/C5HS5C)**, UCI Machine Learning Repository (2020), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). It adds derived measurements, model scores, visualizations and explanations. See [data provenance](data/README.md) for the full input and evaluation contract.
