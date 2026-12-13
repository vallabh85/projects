# Scheme Atlas

**A multilingual government scheme assistant with traceable evidence**

[![Application checks](https://github.com/vallabh85/projects/actions/workflows/scheme-data.yml/badge.svg?branch=main)](https://github.com/vallabh85/projects/actions/workflows/scheme-data.yml)

A farmer asks a question in Telugu. The source document is in English. Can we surface the relevant scheme, explain the criteria and show exactly where each statement came from?

Scheme Atlas searches official excerpts in English, Hindi and Telugu. It returns up to three possible matches, separates eligibility conditions from benefits and documents, and links every excerpt to its official page. Use it as an educational prototype. **All 51 records are partial. Verify eligibility, current rules and required documents with the responsible department.**

[Quick start](#quick-start) · [Evaluation](evaluation/README.md) · [Deployment](docs/DEPLOY.md) · [Interview notes](docs/INTERVIEW.md) · [Contributing](CONTRIBUTING.md)

## Demo

Try **తెలంగాణలో రైతులకు బీమా పథకం ఉందా?** or **महाराष्ट्र में दिव्यांग छात्रों के लिए छात्रवृत्ति है?**. The browser shows original evidence alongside translations. Click the short citation ID to open the source. Each result shows the source section and collection date. The API also includes the full chunk ID.

<!-- Demo GIF placeholder: replace with ![Telugu search, evidence and portal link](docs/demo.gif) after recording a synthetic session. -->

| Search example | What to inspect |
| --- | --- |
| I am a farmer in Telangana. Is there life insurance for farmers? | Look for Rythu Bima and compare the age condition with the original quote. |
| I am a 70-year-old farmer in Telangana. | Check the age warning attached to the cited condition. |
| Write a cake recipe | Check the fallback message and official portal link. |

## Quick start

Use Python 3.11 or 3.12. The checks use Python 3.12 and CPU inference. Clone the repository or [download the ZIP](https://github.com/vallabh85/projects/archive/refs/heads/main.zip).

```powershell
git clone https://github.com/vallabh85/projects.git
cd projects/multilingual-scheme-assistant
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[search,app]"
.\.venv\Scripts\python.exe -m scheme_assistant.prepare
.\.venv\Scripts\python.exe -m scheme_assistant.search --build
.\.venv\Scripts\python.exe -m uvicorn scheme_assistant.web:app --port 7860 --no-access-log
```

On Linux or macOS use `python3 -m venv .venv`, then `source .venv/bin/activate` and use `python` for the remaining commands. Run from this folder so relative paths resolve. First setup downloads PyTorch and the public E5 model. No API key is required.

Open [Gradio](http://127.0.0.1:7860/ui/) or [FastAPI docs](http://127.0.0.1:7860/docs). For the Docker path see the [deployment guide](docs/DEPLOY.md).

```powershell
$body = @{query="I am a farmer in Telangana looking for insurance"; language="en"} | ConvertTo-Json
Invoke-RestMethod -Uri http://127.0.0.1:7860/ask -Method Post -ContentType "application/json" -Body $body | ConvertTo-Json -Depth 8
```

Use `GET /health` for liveness. POST `/ask` accepts a 1–500 character query and an optional language code (en, hi, te). Omit the code for script detection. Passing identifiers or bank details is unnecessary.

## Architecture

```mermaid
flowchart TD
  A[Official pages and PDFs] --> B[Curated facts and source checks]
  B --> C[Section windows and E5 vectors]
  C --> D[(FAISS exact index)]
  E[Gradio or FastAPI] --> F[Detect language]
  F --> G{Ollama enabled?}
  G -->|Yes| H[English translation and JSON profile]
  G -->|No| I[Direct multilingual query]
  I --> J[Score passages]
  H --> J
  D --> J
  J --> K[State and topic filter]
  K --> L[Optional cross-encoder]
  L --> M{Enough evidence?}
  M -->|No| N[Uncertain reply and portal]
  M -->|Yes| O[Select evidence and localize claims]
  O --> P[Original quotes and links]
```

- **Retrieval.** [Multilingual E5 small](https://huggingface.co/intfloat/multilingual-e5-small) encodes 384-dimensional unit vectors. FAISS IndexFlatIP computes exact cosine rankings. The index manifest binds the model revision, row order and index bytes to avoid stale citations. Only load trusted local artifacts.
- **Filters.** State and program topic narrow the candidates. A person's social category is distinct from a program topic. We do not automatically exclude someone on the basis of a predicted caste or income.
- **Generation.** Direct mode uses extractive answers and a [translation dictionary](data/translation.json) covering the 109 distinct seed excerpts. The optional local model translates questions, extracts a strict profile and generates a constrained answer plan. Code binds claims to known passages. It cannot add a new benefit or an invented URL. A missing document list means unknown.
- **Abstention.** Weak matches fall back to [myScheme](https://www.myscheme.gov.in/). The default 0.78 similarity cutoff and vocabulary gate are heuristics. Cosine similarity is not eligibility probability. The baseline CLI shows raw neighbors without these protections.

Copy `.env.example` to `.env` once if you need overrides. Set `USE_RERANKER=true` to load the [mMARCO reranker](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1). Set `OLLAMA_MODEL=qwen2.5:3b` only after [starting Ollama](docs/DEPLOY.md). Model weights are excluded from Git.

## Updating an existing checkout

After pulling the latest files, stop the app, run the preparation and index build commands again, then restart the server. An older index will not include the updated citations. For Docker, rebuild the image.

## Dataset

[51 starter entries](data/seeds/schemes.jsonl) contain 150 passages from 50 source URLs. There are 48 [MahaDBT](https://mahadbt.maharashtra.gov.in/) education listings, including department variants, two [Telangana initiatives](https://www.telangana.gov.in/government-initiatives/) and one entry from [Telangana's 2026 report, section 5.8.2](https://www.telangana.gov.in/wp-content/uploads/2026/08/Socio-Economic-Outlook-2026.pdf). Collection dates describe when the indexed source excerpts were read. They do not certify that a benefit is still available.

Run `python -m scheme_assistant.prepare --fetch` only after reviewing portal terms. The optional downloader checks robots.txt, waits at least four seconds by default, skips unsupported policies and PDFs, and stops a host on errors. It strips navigation and scripts and records source drift in `data/processed/audit.jsonl`. Audit failures need manual review. PDFs and dynamic pages require separate inspection. The included data was curated from official excerpts, not produced by a verified full live crawl.

## Results

[Reproduction run](https://github.com/vallabh85/projects/actions/runs/49080906913) · [Summary CSV](evaluation/results/context-summary.csv) · [Top five schemes per question](evaluation/results/context-top5.jsonl)

| Retrieval variant | Recall@1 | Recall@3 | Recall@5 | MRR |
| --- | ---: | ---: | ---: | ---: |
| E5 and FAISS | 94.12% | 98.04% | 98.04% | 0.9616 |
| With metadata filtering | 96.08% | 98.04% | 98.04% | 0.9714 |
| With filtering and cross-encoder | 84.31% | 94.12% | 98.04% | 0.8995 |

The metadata filter ranked the intended entry first on **49/51** questions. The cross-encoder reached **43/51**. Filtered first-place hits were 17/17 in English, 17/17 in Hindi, 15/17 in Telugu. These 51 questions represent 17 synthetic scenarios translated into three languages. The examples informed development and are not an independent test of generalization.

**Application check.** Direct mode answered 46 questions and abstained on 5. The intended scheme appeared in the cards for **45/51** prompts. The audit matched 362/362 displayed excerpts to the local text, language entries and source URLs. This verifies attribution only. A page may be outdated or a translation may omit context.

The [evaluation guide](evaluation/README.md) compares the original and updated records, including the three chunk sizes. The current 128-word cap keeps the source excerpts together in 150 passages.

## Reproduce the checks

With the virtual environment active and default index built:

```bash
python -m unittest discover -s tests -v
python scripts/check_search.py
python scripts/audit_answers.py
python -m scheme_assistant.evaluate
```

The evaluation downloads the optional cross-encoder. Scripts write evaluation details under `evaluation/runs/`. See [labeling and error analysis](evaluation/README.md). Use `python scripts/local_model.py` only with Ollama configured.

## Limitations and next experiments

The source set is small and concentrated in two states. Conditions, exclusions, dates and paperwork are incomplete. A relevant scheme is not an approval. The explicit age warning covers only the stored Rythu Bima condition. Mixed-language Latin text can need manual language selection. Hindi and Telugu translations need fluent review, especially for sensitive categories. The demo has no authentication or rate limiting and must not handle personal applications.

Next, collect full central and Telangana scheme guidelines, maintain a dated review queue, test unanswerable and dialect queries, and calibrate abstention on a development split. Run a blind evaluation of translated claim support before changing the default model.
