# Development workflow

Start focused branches from main, for example `data/telangana-farming`, `feat/query-normalization` or `fix/translation-threshold`. Keep data updates separate from model changes so regression causes are easy to isolate. Use pull requests for review and preserve the commit SHA for each benchmark.

Suggested sequence for a new scheme:

1. `data: add dated official excerpts for the new scheme`
2. `test: add three language cases and a confusable neighboring scheme`
3. `feat: show the new document guidance with citations`
4. `eval: compare retrieval and record unsupported questions`
5. `docs: update coverage and remaining gaps`

Install the search and app extras, run `python -m unittest discover -s tests -v`, then repeat the evaluation and answer audit. For changes to a source, check the original page, capture all exclusions and ask a second reviewer to verify translations. Never commit secrets, downloaded models, raw site dumps, personal profiles or unredacted logs. Commit only curated examples and sanitized results.
