# Multilingual Government Scheme Assistant

**Phase 3 · Multilingual passage search**

This Python project searches Indian government scheme excerpts in English, Hindi and Telugu. There is no eligibility engine yet. All included entries are partial. Verify requirements on the official portal before applying.

## Run locally

Download the repository ZIP, extract it and open the multilingual-scheme-assistant folder in VS Code. Use Python 3.11 or 3.12. From PowerShell run the following commands. Skip the copy step if you already have a local .env.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m scheme_assistant
.\.venv\Scripts\python.exe -m scheme_assistant.prepare
```

On Linux or macOS use `python3 -m venv .venv`, `source .venv/bin/activate`, `python -m pip install -e .`, then `python -m scheme_assistant.prepare`. Settings are optional. The offline command needs no API key, GPU or website connection once packages are installed.

## Search with multilingual E5 and FAISS

After preparing the passages, run these commands from the same folder. The optional search dependencies include PyTorch. The first build downloads a public model from Hugging Face. No LLM key is used.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[search]"
.\.venv\Scripts\python.exe -m scheme_assistant.search --build
.\.venv\Scripts\python.exe -m scheme_assistant.search
```

Paste one question per line into the interactive prompt. Press Enter on an empty line to quit. Use fictional situations. Avoid identity numbers, contact information and private application details. Queries are embedded locally. A query passed on the command line may remain in shell history.

- I am a farmer in Telangana. Is there life insurance for farmers?
- मैं तेलंगाना का किसान हूँ। क्या किसानों के लिए जीवन बीमा है?
- నేను తెలంగాణ రైతును. రైతులకు జీవిత బీమా ఉందా?

For a single machine-readable response, use the following command with the virtual environment active.

```bash
python -m scheme_assistant.search --top-k 3 --json "Which scheme covers farmers in Telangana?"
```

Each result includes the original excerpt, source URL, scheme ID, chunk ID, review status, rank and cosine similarity. Verify the entire section on the official website. **Even an unrelated question will return neighbors.** The baseline cannot decide eligibility or abstain reliably. It performs no translation, profile extraction, filtering, reranking or answer generation. Several passages may refer to the same scheme.

### Why this baseline works

1. [embeddings.py](src/scheme_assistant/embeddings.py) follows [multilingual E5](https://huggingface.co/intfloat/multilingual-e5-small) by adding `query: ` or `passage: ` before tokenization. The model maps text into a shared multilingual space. We average token vectors while ignoring padding and scale the result to length one. Inputs above 512 model tokens are rejected to avoid losing conditions.
2. [retrieval.py](src/scheme_assistant/retrieval.py) adds the scheme name, location and section to each short excerpt for context. It uses FAISS IndexFlatIP to check every vector. For unit vectors the inner product equals cosine similarity. At this scale an exact search gives a straightforward baseline without approximation error. The score measures similarity, not the chance of qualifying.
3. [search.py](src/scheme_assistant/search.py) loads the saved index and checks the model revision, file hashes and row count. The order of the JSONL rows determines which passage and URL belong to each vector. Rebuild after changing a corpus. Only load trusted local builds.

The default input is `data/chunks/words-128-overlap-12.jsonl`. Use the same `--corpus` option when building and searching a different file. Each stem gets a separate directory in `artifacts/`. Override it with `--index` if two input files have the same name. The 128-word setting is provisional.

Run `python scripts/check_search.py` to build a temporary index, reload it, print three rankings and check stale input rejection. This is a smoke check. Recall and MRR require an independently labeled question set.

### One observed failure mode

In [the CPU run](https://github.com/vallabh85/projects/actions/runs/49001813306), the farmer-insurance prompt ranked the Rythu Bima eligibility excerpt first in all three languages. Its benefit excerpt only appeared in the top three for Telugu. In English the next result was Cheyutha at 0.8592, close to Rythu Bima at 0.8618. The shared state name may contribute to that near-tie. The observation is a reason to test hard negatives, such as different schemes from the same state, before choosing a confidence threshold.

## Inspect the output

- [Seed records](data/seeds/schemes.jsonl) contain one JSON object per line. The stable IDs identify portal entries, including separate department variants. The collection date refers to reading indexed official excerpts. It does not establish that a scheme is active.
- `data/processed/schemes.jsonl` contains validated records. An empty documents list means the excerpt did not establish a document requirement. Even a nonempty list can be incomplete.
- `data/chunks/words-64-overlap-12.jsonl` and its 128 and 256 counterparts hold passage text, metadata, word offsets, original URLs and content-based IDs. Join to the processed record by scheme ID, source ID and section for the exact quotation and locator. The word limit applies to evidence, excluding the title. Word counts are different from model tokens.
- Run `python -m scheme_assistant --schema` to display the data contract. Use `python -m scheme_assistant --validate one.json` for a single record.

### Collection and review

The sample is skewed toward education in Maharashtra. It includes 48 [MahaDBT](https://mahadbt.maharashtra.gov.in/) listings, two entries from the [Telangana initiatives page](https://www.telangana.gov.in/government-initiatives/) and one from [Telangana's 2026 report, section 5.8.2](https://www.telangana.gov.in/wp-content/uploads/2026/08/Socio-Economic-Outlook-2026.pdf). Each record carries the direct source URL. Source wording, including occasional spelling inconsistencies, is retained. Scope tags are provisional. A state's scholarship implementation may differ from a national program.

Run `python -m scheme_assistant.prepare --fetch` to request refreshed copies of the listed HTML pages. Check site terms before running. Use one process. It consults robots.txt, waits at least four seconds by default between requests to a host, honors longer delays and stops that host on errors. It skips redirects, missing or unsupported policies, PDFs and unapproved hosts. Static HTML only. No login, form submission or JavaScript rendering.

The optional run stores dated snapshots and extracted text under `data/raw/`. Examine `data/processed/audit.jsonl` for each quote. A match only proves the words appear on the page. A changed page, encoding issue or dynamic content can cause a miss. Confirm the correct section manually, including tables, footnotes and exceptions. Review PDFs separately using their section locators. Never enable a record solely because its quotes match.

To expand, copy the seed file to a local working file. Read the complete official guidelines, add all conditions, exclusions, amounts, document requirements and dates with source references. Validate geographic reach and whether applications are open. Check the normalized English text against the original. Mark an entry reviewed only after these checks. Run `python -m scheme_assistant.prepare --input working.jsonl --reviewed-only` to select reviewed entries. The included seed file should fail this gate. Keep training examples fictional and exclude user profiles, identity numbers and API keys from Git.

### How the code works

1. [config.py](src/scheme_assistant/config.py) reads process settings before local defaults. [schema.py](src/scheme_assistant/schema.py) rejects duplicate references, missing evidence, future dates and unapproved sources.
2. [collect.py](src/scheme_assistant/collect.py) keeps downloaded pages separate from curated facts. It removes scripts and navigation and collapses spaces. Preserve words such as “except”, income limits, currency and original-language text.
3. [prepare.py](src/scheme_assistant/prepare.py) normalizes Unicode, removes duplicate quotes within a source and section, and splits long text with a sliding window. No chunk mixes schemes. A 64-word window with 12 words of overlap advances 52 words at a time.

### Practice

Run `python -m scheme_assistant.prepare --sizes 6 --overlap 2`. Find tg-rythu-bima in the new output. Compare offsets 0 and 4 in the eligibility section. Which two words occur in both windows? Tiny windows are only for inspecting the mechanics.

For the later size experiment, collect longer complete sections first. The short seed excerpts fit within 64 words, so the three default settings cannot demonstrate a meaningful accuracy difference. Compare sizes on the same reviewed questions and report results separately by language. Verify local phrasing and translations with fluent speakers. No retrieval or faithfulness scores have been measured.
