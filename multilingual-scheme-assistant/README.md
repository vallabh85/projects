# Multilingual Government Scheme Assistant

**Phase 2 · Building a traceable retrieval dataset**

This Python project prepares Indian government scheme excerpts for later search in English, Hindi and Telugu. There is no eligibility engine yet. All included entries are partial. Verify requirements on the official portal before applying.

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
