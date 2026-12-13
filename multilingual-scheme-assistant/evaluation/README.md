# Evaluation protocol

The [frozen questions](cases/questions.jsonl) are 17 synthetic situations in three scripts. Each row has a group ID, a language, one query and a list of relevant portal entries. These are **retrieval targets**. They are not eligibility decisions. The same intent in three languages counts as three searches but only one independent scenario. Labels were authored from the seed data. They have not been independently adjudicated.

## Reproduce

Run from the project folder in an activated environment after installing the search dependencies.

```bash
python -m scheme_assistant.evaluate
```

## December 13, 2026 · Benefit context update

The same 51 questions were rerun after revising three Telangana benefits. The retrieval algorithm and labels stayed fixed. See [the run](https://github.com/vallabh85/projects/actions/runs/49080906913), [current scores](results/context-summary.csv) and [rankings](results/context-top5.jsonl). The original artifacts are retained below for comparison.

- [Rythu Bima, section 5.8.2](https://www.telangana.gov.in/wp-content/uploads/2026/08/Socio-Economic-Outlook-2026.pdf#page=89) now includes the event that triggers the nominee payment.
- [Cheyutha and Gruha Jyothi](https://www.telangana.gov.in/government-initiatives/) now specify the hospital network and the rule above the monthly electricity threshold respectively. The source does not give enough detail here to calculate a particular bill.
- New checks verify that the qualifiers appear in English, Hindi and Telugu, and that source locations reach the displayed cards. The original [claim review](results/claim-review.jsonl) describes the earlier excerpts.

### Current baseline window comparison

| Word limit | Passages | Recall@1 | Recall@5 | MRR |
| ---: | ---: | ---: | ---: | ---: |
| 6 | 217 | 92.16% | 98.04% | 0.9489 |
| 10 | 163 | 94.12% | 98.04% | 0.9616 |
| 128 | 150 | 94.12% | 98.04% | 0.9616 |

All three experimental limits use a two-word overlap. The 128-word cap avoids splitting a qualifier from the benefit it limits. Its default 12-word overlap in the app is unused because the source excerpts are shorter than the cap.

### Changed ranks after metadata filtering

| Scenario | Language | Before | After |
| ---: | --- | ---: | ---: |
| 1 | en | 3 | 1 |
| 1 | hi | 3 | 1 |
| 1 | te | 3 | 1 |

The direct-mode app abstained on these scenario and language pairs: 6 en, 9 en, 10 te, 12 hi, 13 te. The positive-only sample cannot establish how often unrelated questions are rejected. Repeating the same examples during development makes this a regression check.

## Original benchmark · December 12, 2026

Use commit 774abea for the original retrieval results and 64331c1 for the original app audit. The commands above run on your current checkout.

The script creates temporary indexes, logs the model revisions, and writes per-query traces and summaries under `evaluation/runs/`. The [recorded summary](results/summary.csv) and [128-word traces](results/top5.jsonl) come from [GitHub Actions run 49005508410](https://github.com/vallabh85/projects/actions/runs/49005508410) at commit `774abea`. The E5 revision is `fd1525a9fd15316a2d503bf26ab031a61d056e98` and the cross-encoder revision is `1427fd652930e4ba29e8149678df786c240d8825`. The second revision was pinned after the first run. Use the run artifact for all window sizes.

1. Search all passages with the same E5 encoder and FAISS inner product. No profile or language model sees the expected labels.
2. For filtering, identify a single explicit state and topic using rules in each language. Leave ambiguous fields open. Keep national records. Applying the metadata mask after exhaustive scoring yields the same candidate set as prefiltering. No top-k truncation occurs before the mask.
3. For reranking, rescore the first 12 remaining passages with multilingual mMARCO MiniLM. Append the tail in its original order. Keep the first occurrence of each scheme ID before scoring each variant.
4. Recall@k is the fraction of labeled IDs in the first k unique schemes. With one target per row this equals hit rate. Reciprocal rank is one divided by the first correct scheme's position, zero if absent. MRR averages that value over questions. Example: rank 4 contributes 0 to Recall@3, 1 to Recall@5 and 0.25 to MRR.
5. The experiment scores raw retrieval before the app’s confidence gate and optional Ollama planner. An answer shown in the UI can differ. A correct ID alone cannot establish that the right paragraph was retrieved.

### Word limits and two-word overlap

| Limit | Passages | Recall@1 | Recall@5 | MRR |
|---:|---:|---:|---:|---:|
| 6 | 208 | 88.24% | 98.04% | 0.91953 |
| 10 | 159 | 86.27% | 98.04% | 0.91095 |
| 128 | 150 | 86.27% | 98.04% | 0.91095 |

Six words gained one first-place hit but generated 58 extra passages and split conditions. For example, the final word in “landholding farmers aged 18 to 59 years” is separated from the first six. The 128-word limit keeps all 150 snippets intact with the same Recall@5. Production defaults to 12 words of overlap, which has no effect on this dataset because no 128-word boundary is crossed. Retest with complete sections and a held-out split before generalizing. The 6/10/128 comparison is for baseline retrieval only.

### Error analysis

- Group 1, all languages. A landowner asks about insurance without using “farmer”. The correct scheme ranked third with filtering. The state was recognized but the topic vocabulary missed the land description. Test bilingual synonyms and paraphrases on a new validation set.
- Group 4, Telugu. The disability scholarship ranked 24th in all three variants. The education tag is shared with almost the entire corpus. Audit paraphrases with fluent speakers and compare translation with direct retrieval.
- Group 12, Telugu. An ST vocational training question ranked the SC entry first. The two titles have similar text. A system must never guess a user's social category. Require explicit confirmation of the target program and check the original conditions.
- A page can change after indexing. The dated audit command flags missing text; it cannot verify that an application window remains open. Recheck portal notices before promoting any revised record.

## Expanding the set without leakage

Write scenarios from new official documents first. Request two independent labels including all plausible scheme IDs and supporting passages. Reconcile differences before inspecting model results. Keep paraphrases and translations in the same split. Add unanswerable, out-of-state, code-switched, dialect and expired-scheme cases. Evaluate abstention separately from this positive-only set. Tune thresholds on development cases and report on untouched test groups. This release uses an exploratory set for model selection, so its scores should not be treated as unseen production performance.

## Answer support

Run `python scripts/audit_answers.py` after building the default index. It compares every returned excerpt, section, translation lookup, ID and URL with the local corpus. A perfect mechanical check can coexist with incorrect translations or stale facts. For semantic faithfulness, break each answer into claims, compare each claim with its cited passage, label supported, unsupported or uncertain, and divide the supported count by all factual claims. Report abstentions separately. Ask a second fluent reviewer to check negation, income thresholds, land units and age limits. Keep translation quality and freshness separate from citation integrity.

### Recorded answer audit

The [integration run](https://github.com/vallabh85/projects/actions/runs/49006303425) exercised the application with Ollama off. It returned cards for 46 of 51 questions and abstained on 5. In 45 of 51 cases (88.24%), the target appeared somewhere in the returned cards. When it answered, the target appeared in 45/46 responses. This does not mean every displayed candidate was relevant. Questions 6 and 9 in English, 10 and 13 in Telugu, and 12 in Hindi were rejected. Each had a known target. Test these false abstentions against unrelated prompts before changing the gate.

The mechanical check found 362/362 displayed claims linked to matching stored text, language entry, section, URL and scheme ID. This checks consistency within the app. It cannot verify external truth.

For a narrower **claim faithfulness spot check**, the [review log](results/claim-review.jsonl) covers the target scheme cards for groups 1–3 in all three languages, with one eligibility fragment and one benefit per card. The 18 displayed fragments conveyed the same basic information as the cited excerpts, including age, amount and monthly limits. This was an AI-assisted comparison against the source wording, **not an independent human rating**. It covers six distinct source fragments and should not be extrapolated. The original answers were incomplete. For example, the original insurance payment excerpt lacked the triggering event and the treatment excerpt omitted the empanelled-hospital restriction. Those contextual gaps matter even when wording matches. Treat these as leads for verification and never as standalone application instructions.
