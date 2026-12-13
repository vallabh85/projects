# Scheme Atlas · Interview preparation

Use these statements after reproducing the run and explaining the code yourself. Describe the work as AI-assisted and distinguish what you implemented, reviewed and learned. Do not claim an enrollment outcome, production traffic or independently verified eligibility.

The December 13 [regression run](../evaluation/README.md) reuses the development questions. The change in rank is specific to this set.

## Three resume bullets

- Built a multilingual scheme discovery prototype with FastAPI, Gradio, multilingual E5 and FAISS, indexing 150 evidence passages from 51 partial government program entries.
- Evaluated 51 synthetic prompts across English, Hindi and Telugu. Improved first-result recall from 94.1% to 96.1% with metadata filtering and kept cross-encoder reranking optional after its MRR fell to 0.900.
- Automated Docker and API checks plus citation tracing for 362 displayed claims across 46 answered prompts, linking each excerpt to a source URL and chunk ID.

## Two-minute pitch

A person looking for financial assistance might describe a situation in Telugu while the relevant scheme is explained in English. I wanted to see how reliably a search system could connect the two and show the evidence behind each result.

I built Scheme Atlas with AI assistance. I started with 51 partial scheme entries from government portals. I kept an original quote, source URL and section for each fact. Eligibility and benefits are separated so the user can tell the difference between a condition and what a scheme offers.

Multilingual E5 maps the question and the passages into the same 384-dimensional space. FAISS compares normalized vectors. At just 150 passages, exact search is simple and removes approximate indexing as a source of error. I also added optional local model support for translation, structured profile extraction and selecting the evidence to show first. The final claims come from a controlled set of excerpts and translations.

The interesting result was that a more complicated pipeline did worse. On 17 scenarios expressed in three languages, metadata filtering put the intended scheme first on 49 of 51 prompts. Adding a cross-encoder reduced that to 43. I kept filtering as the default and documented a Telugu query where the target ranked 24th.

The app shows sources and can decline to answer. I checked that displayed claims point to the right stored passages. That doesn't guarantee that every translation is correct or that a rule is current. The dataset is heavily weighted toward education. My next step would be to add complete Telangana and central scheme documents, then run a blind evaluation with fluent reviewers and questions outside the catalog.

## Fifteen follow-up questions

1. **Why retrieval instead of fine-tuning?** The rules change. Updating versioned evidence and rebuilding a small index is easier to inspect than trying to remove stale facts from model weights. Generation is restricted to evidence planning.
2. **How can Telugu retrieve an English document?** E5 was trained to place related multilingual text nearby. Direct search uses the original question. Optional local translation creates another path that needs its own evaluation.
3. **Why two prefixes?** E5's retrieval setup distinguishes a question from a passage. I keep the prefixes identical between the build and query paths, including for non-English text.
4. **Why mean pooling?** The transformer returns contextual vectors per token. Multiplying by the attention mask and dividing by the number of real tokens prevents padding from changing the average.
5. **Why IndexFlatIP?** After L2 normalization, inner product equals cosine similarity. With 150 vectors, a full scan is cheap. Its vector storage is 150 × 384 × 4 = 230,400 bytes before overhead.
6. **What would change at one million passages?** Raw float vectors would occupy roughly 1.54 GB. I would compare HNSW or IVF against the exact baseline on recall, latency percentiles, memory and update cost.
7. **Why count unique schemes?** A single scheme could have eligibility, benefits and document passages in the first three positions. Counting its first occurrence aligns the metric with the user's goal of finding programs. Evidence retrieval needs a separate section-level metric.
8. **How do you handle an unknown state?** The rule-based path recognizes only the covered states. Ambiguous mentions leave the filter open. A more complete system should explicitly flag unsupported states, handle aliases and separate residence from study location.
9. **Why did the cross-encoder hurt?** It changed the order of short, similar passages. Domain mismatch and missing context are plausible explanations. I cannot prove the cause from this small set. I would inspect pair scores, increase contextual evidence and test on held-out groups.
10. **Why keep a 128-word limit?** A six-word limit lost one first-place hit and added 67 passages, splitting some conditions across boundaries. All sizes tied at Recall@5. The larger cap keeps the current quotes intact and simplifies attribution. Longer documents may change that choice.
11. **How do you reduce hallucinations?** The local model must choose a known ID and a section. Code supplies the claim, URL and excerpt from the stored source. Unknown selections are rejected. Missing paperwork is reported as unknown.
12. **How is faithfulness different from recall?** Recall asks whether we found the right program. Faithfulness asks whether a claim follows from its cited source. A wrong scheme can have perfectly copied evidence. Matching text alone cannot validate a translated interpretation.
13. **What happens if someone shares sensitive details?** Keep descriptions short, avoid collecting identifiers and use local inference. The project does not save profiles. Browser history, server infrastructure or logs outside the app may still retain data. Public rollout would require explicit privacy review.
14. **How did you avoid leakage?** The ranker sees queries and candidate passages, never answer IDs. The scenarios were written from the same corpus and used for configuration selection, so this is an exploratory set. A future blind test must separate all translations of an intent as one group.
15. **What failed in Telugu?** The disability scholarship ranked 24th and an ST reimbursement query retrieved the SC entry first. I would test bilingual terminology, transliterated names and confusion pairs. I would never infer a sensitive attribute from a person's name or make a binding eligibility decision.
