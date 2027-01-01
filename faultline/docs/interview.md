# FaultLine interview guide

## A 60-second demonstration

Open [the simulator](../FaultLine.html) in a local browser. Case 8847 is a correctly flagged failure. Move the torque slider, watch the score change and show that the original label disappears. A modified reading has no known outcome. Reset it, then load case 8691 to show a failure the model missed.

Switch to **Evaluation**. An all-clear rule looks impressive at 98.05% accuracy. It misses all 39 failures. The boosted model at the validation cutoff detects 30 with 24 false alarms. Select **50-point baseline**. Now it detects 28 with just one false alarm. The better policy depends on the cost of a miss relative to an unnecessary inspection.

Finish by clicking the false-alarm count. It opens the actual observation behind the number. Explain why predicting synthetic failure status is different from forecasting downtime in a factory.

## Questions to practise

**1. How can 98% accuracy be useless?**

There are 1,961 negative and 39 positive cases in the test segment. Always predicting normal gets 1,961 out of 2,000 correct with zero recall. I would lead with the counts, recall, precision and average precision.

**2. Which columns would leak the answer?**

The five failure flags describe the outcome. The two identifiers also let a learner exploit record order or product serials. Training uses an explicit list of six inputs. The flags are opened for error analysis after scoring. The regression test flips test labels and removes audit flags to check that this cannot change the fitted scores or chosen thresholds.

**3. Why hold out a contiguous block?**

Adjacent observations in a simulated process can be similar. Random splitting can put close neighbours on both sides of the split. Ordered blocks expose changes between segments. They do not establish performance on unseen machines because the data lacks machine histories and verified timestamps.

**4. What did feature engineering contribute?**

Using the same tree settings and partition, adding temperature difference, mechanical power and torque times wear improved test average precision from 0.715 to 0.820. At the separate validation cutoffs, both models detected 30 failures. The derived features reduced false alarms from 43 to 24. The simulator is based on physical relationships, so the improvement may be specific to this benchmark.

**5. Why F2? Did threshold tuning succeed?**

F2 gives missed positives four times the weight of false positives in its denominator. On this test block, the validation cutoff increased recall but had lower F2 than 0.5. That is a useful negative result. Reporting the test winner as an optimized deployment policy would reuse the holdout for model selection.

**6. How would you decide whether those two extra detections are worthwhile?**

The lower cutoff adds 23 false alarms for two fewer missed failures. If only those two error types have costs, it has a lower observed cost when one missed failure costs more than 11.5 false alarms. This calculation is descriptive. Actual costs and a fresh validation period are needed before selecting a policy.

**7. How do the explanations work?**

The dashboard compares the current inputs with one training record. For each subset of the six inputs, missing values come from that reference. The model recomputes the derived features and scores all 64 combinations. Exact Shapley weights allocate the difference in scores. The choice of reference matters, and hybrid inputs can be unrealistic.

**8. What is the biggest weakness?**

Eight of nine misses carry the tool-wear flag. Case 8691 is one example. No heat-dissipation or random-failure cases occur among the held-out positives. Those modes have no measurable test recall here. More representative machine histories and labelled failure events are needed.

**9. Can the dashboard predict a breakdown tomorrow?**

No. It classifies a single observation. For a 24-hour warning system I would need asset IDs, timestamps, failure events, maintenance intervals and explicit observation windows. I would keep the label horizon out of the input window and evaluate lead time and false alarms per machine-day.

**10. Why run inference in JavaScript?**

The model is compact enough to share as numbers in one HTML file. No server or API key is required. The parity test compares all 2,000 scores against the Python output and the explanation test checks that contributions sum to the observed change.

## Make it your own

Before using this project in an interview, rebuild it and make a change you can explain. One exercise is to choose a threshold that maximizes recall while keeping validation precision above a stated floor. Freeze the rule before evaluating it on new data. Record the trade-off and be transparent about AI assistance and your own contribution.

**Example résumé wording after hands-on work**

> Evaluated machine-failure classifiers on 10,000 synthetic observations, reducing false alarms from 43 to 24 at 76.9% recall on a 2,000-record holdout through sensor feature engineering.

> Validated offline JavaScript inference against scikit-learn on 2,000 test records and checked additive Shapley explanations over 64 input combinations per record.
