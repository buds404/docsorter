# DocSorter: Automated Document Processing

[![CI](https://github.com/buds404/docsorter/actions/workflows/ci.yml/badge.svg)](https://github.com/buds404/docsorter/actions/workflows/ci.yml)

DocSorter reads the documents you drop into a folder or upload in your browser. It works out what each one is, pulls out the key details, gives it a clear name and files it in the right folder. It runs **free and private on your own computer** using a local AI model. Nothing has to leave your machine.

```
inbox/scan_0042.pdf  →  organized/Invoices/2026/11/2026-11-28_Invoice_AcmeOfficeSupplies_INV20260142_550.00USD.pdf
inbox/IMG_1180.png   →  organized/Receipts/2026/12/2026-12-03_Receipt_BeanThereCoffee_7.75USD.png
inbox/notes.txt      →  organized/Needs_Review/2026-12-14_Unknown__Notes.txt
```

## Features

- **Reads many formats:** PDF, Word (DOCX), images (PNG, JPG, TIFF) and plain text. Scanned PDFs and photos are read with OCR (Tesseract).
- **Classifies six document types:** invoices, receipts, bank statements, contracts, resumes and ID documents.
- **Extracts key fields:** date, vendor or other party, total amount, currency and reference number.
- **Renames and organizes:** files go to `Type/Year/Month/` with a consistent name. Existing files are never overwritten.
- **Swappable AI:**
  - **Ollama** (default): a free, open AI model running locally.
  - **Rules mode:** keyword and pattern matching. It is instant, offline and always there as a fallback.
  - **Claude API** (optional): a paid cloud upgrade for the hardest documents.
- **Human in the loop:** low-confidence or unrecognized files go to a **Needs review** queue, where you pick the right type in one click.
- **Dashboard:** drag-and-drop upload, live stats, per-type chart, review queue and a full history.
- **Two ways to run:** a web app and a background folder watcher. Both share the same pipeline.

## How it works

```mermaid
flowchart LR
    A[Upload or inbox folder] --> B[Validate<br/>type, size, duplicates]
    B --> C[Extract text<br/>PDF · DOCX · OCR]
    C --> D{Classify}
    D -->|1st| E[Ollama<br/>local AI]
    D -->|fallback| F[Rules mode]
    D -.->|optional| G[Claude API]
    E & F & G --> H{Confident?}
    H -->|yes| I[Rename and file<br/>Type/Year/Month]
    H -->|no| J[Needs_Review]
    I & J --> K[(SQLite log)]
    K --> L[Dashboard]
```

| Module | Job |
|---|---|
| `extract.py` | Detects the real file type from its content and extracts text, with OCR for scans |
| `classifiers/` | The swappable AI chain: `ollama.py`, `rules.py`, `claude.py` |
| `naming.py` | Builds safe file names and folder paths |
| `storage/` | Storage interface plus the local-folder implementation (a Google Drive adapter can plug in here) |
| `pipeline.py` | Runs the steps and handles duplicates, review and approval |
| `db.py` | SQLite history of every document |
| `web/` | FastAPI app and the dashboard |
| `watcher.py` | Watches the inbox folder |

## Quick start

### Option 1: Docker (easiest)

```bash
git clone https://github.com/buds404/docsorter.git
cd docsorter
docker compose up -d
docker compose exec ollama ollama pull llama3.2   # one-time model download (about 2 GB)
```

Open **http://localhost:8000** and drop in some documents. Files dropped into `data/inbox/` are processed automatically too.

### Option 2: Python

Requirements: Python 3.11+, plus [Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html) for scans and photos, and [Ollama](https://ollama.com/download) for the local AI. Both are optional, because rules mode works without them.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env

ollama pull llama3.2               # optional: free local AI

docsorter samples                  # create demo documents in data/inbox
docsorter process data/inbox -v    # process them once
docsorter serve                    # dashboard at http://127.0.0.1:8000
docsorter watch                    # or: keep watching the inbox folder
```

No AI installed? Set `DOCSORTER_PROVIDERS=rules` to run fully offline with zero setup.

## Configuration

All settings live in `.env`. See [`.env.example`](.env.example) for the full list.

| Setting | Default | What it does |
|---|---|---|
| `DOCSORTER_PROVIDERS` | `ollama,rules` | AI chain, tried in order (`ollama`, `rules`, `claude`) |
| `DOCSORTER_OLLAMA_MODEL` | `llama3.2` | Any Ollama model, such as `qwen2.5` or `mistral` |
| `DOCSORTER_CONFIDENCE_THRESHOLD` | `0.6` | Files below this go to `Needs_Review` |
| `DOCSORTER_KEEP_ORIGINALS` | `true` | Copy instead of move, so originals stay untouched |
| `DOCSORTER_REDACT_PII` | `true` | Mask personal data before text goes to a cloud AI |
| `DOCSORTER_MAX_FILE_MB` | `20` | Upload size limit |
| `DOCSORTER_API_TOKEN` | *(none)* | Requires a bearer token on the API. Set this before exposing the app beyond localhost |

## Security and privacy

Security was built in from the start, not added at the end.

- **Local first:** the default AI runs on your machine, and the server only listens on `127.0.0.1`.
- **No secrets in code:** keys are read from the environment or `.env`, which is git-ignored. They are never logged or shown.
- **Untrusted files are handled carefully:**
  - The file type is checked from the file's content, not its extension. A renamed `.exe` is rejected.
  - Uploads are streamed with a hard size limit.
  - ZIP-bomb checks for Word files, a page limit for PDFs and image-bomb protection for pictures.
  - File names are sanitized, and every write is confined to the output folder, which blocks path traversal.
  - Files are never overwritten, and originals are kept by default.
- **Web hardening:**
  - CSRF tokens on every change.
  - A Host header allow-list, which blocks DNS rebinding.
  - A strict Content-Security-Policy, anti-framing headers and an optional API token.
  - The front end never uses `innerHTML` with data.
- **Prompt-injection aware:** document text is treated as data, and AI output must match a strict JSON schema before it is used.
- **Personal data:**
  - ID documents keep only their expiry date. Names, numbers and dates of birth are never stored.
  - Text sent to a cloud AI is redacted first, masking emails, card and account numbers, SSNs and passport numbers.
  - Document text is never saved to the database.
- **Container:** runs as a non-root user with a read-only filesystem, all capabilities dropped and `no-new-privileges`. Ollama is not exposed to the host.

## Testing

```bash
pytest          # 58 tests, no network or AI needed
ruff check .    # lint, including security rules (bandit)
```

The tests use made-up sample documents (`docsorter samples`) and cover extraction, classification, naming, storage safety, PII redaction, the API's security controls, provider fallback and the folder watcher. GitHub Actions runs them on Python 3.11 to 3.13.

## Optional: Claude API

For the highest accuracy on messy documents:

```bash
pip install -e ".[claude]"
# in .env:
DOCSORTER_PROVIDERS=claude,ollama,rules
ANTHROPIC_API_KEY=...
```

Personal data is redacted before any text is sent. If the API is unreachable, DocSorter falls back to the next provider automatically.

## Roadmap

- [ ] Google Drive storage adapter (the `Storage` interface is ready)
- [ ] Export the history to CSV or Google Sheets
- [ ] Email inbox ingestion
- [ ] Accuracy report against a labelled test set

## License

MIT
