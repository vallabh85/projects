# Benchmark data

FaultLine uses the **[AI4I 2020 Predictive Maintenance Dataset](https://doi.org/10.24432/C5HS5C)**, UCI Machine Learning Repository (2020), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [source catalogue](https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset) describes the simulation and its failure modes. See also S. Matzka, *Explainable Artificial Intelligence for Predictive Maintenance Applications* (2020).

Run `python tools/fetch_data.py` from the project directory. The downloader reads only the named CSV member of the official archive. It verifies the header, ordered identifiers, row count, binary labels and SHA-256 checksum before writing the original bytes. The training data stays out of Git.

## Evaluation contract

- Model inputs are product grade, air temperature, process temperature, rotation speed, torque and tool wear. The outcome is `Machine failure` for the same observation.
- Never feed the model either identifier or any of the five failure-mode indicators. The indicators describe outcomes. They are useful for auditing missed cases after scoring.
- Keep the published row order. Train on IDs 1–6000, tune thresholds on 6001–8000 and evaluate on 8001–10000. This tests a change of segment. IDs are not verified timestamps or independent machines.
- Compare a constant predictor, logistic regression and shallow boosted trees. Compare the same trees with and without three derived sensor measurements. Select alert thresholds on validation F2 before scoring the test segment.
- The exported demo contains transformed measurements, labels and derived scores from this source. Attribution and the CC BY 4.0 link travel with it. There is no endorsement by UCI.

These records are synthetic and do not contain a future failure horizon. This project is an educational classification benchmark. It must not be used to control equipment.
