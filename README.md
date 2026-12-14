# DocuFlow AI: Automated Document Processing for Accounting Teams

[![CI](https://github.com/buds404/docsorter/actions/workflows/ci.yml/badge.svg)](https://github.com/buds404/docsorter/actions/workflows/ci.yml)

DocuFlow AI reads the invoices, receipts, bank statements, purchase orders and expense reports that pile up in an accounting team's inbox. It works out what each document is, extracts the details an accountant needs, and shows every value next to the page it came from. Once a person approves it, the file gets a standard name and goes into the right folder.

It runs **free and private on your own computer** with a local AI model. A paid cloud model (Claude) is an optional upgrade, not a requirement.

```
scan_0042.pdf   →  Documents/Invoices/2026/November/Invoice_ABCTrading_2026-11-28.pdf
IMG_1180.png    →  Documents/Receipts/2026/December/Receipt_SunriseMartExampleBranch_2026-12-03.png
po_xyz.pdf      →  Documents/Purchase Orders/2026/PurchaseOrder_XYZCompany_PO1024.pdf
statement.pdf   →  Documents/Bank Statements/2026/BankStatement_BayviewSavingsBank_2026-11.pdf
```

![Review screen: the document on the left, extracted values with their source text on the right](docs/screenshots/review.png)

## What it does

- **Six document types, each with its own fields**

  | Type | Fields |
  |---|---|
  | Invoice | vendor, invoice number, invoice date, due date, total, currency |
  | Receipt | merchant, transaction date, receipt number, total, currency |
  | Bank statement | bank, account holder, period start and end, opening and closing balance, currency |
  | Purchase order | supplier, PO number, order date, total, currency |
  | Expense report | employee, report date, expense category, total, currency |
  | Other | title, party, document date |

- **No invented values.** Every value must be found in the document's text. A value that cannot be traced back to the page is flagged as uncertain, and a missing value is shown as "Not found" instead of being guessed. Each value keeps the line of text it came from and its page number.
- **Reads digital and scanned documents.** Text PDFs are read directly. Scanned PDFs and photos go through OCR (Tesseract), after OpenCV straightens skewed pages, fixes rotation and evens out poor lighting. Multi-page PDFs and TIFFs are supported, as are Word and plain-text files.
- **A person stays in control.** Nothing is filed until someone approves it. The review screen shows the page and the extracted values side by side. Clicking a value highlights where it came from. Corrections, the file name and the document type can all be changed before approving. Automatic filing of confident results is available as an opt-in setting.
- **Standard names and folders.** Approved files are renamed (`Invoice_ABCTrading_2026-11-28.pdf`) and moved into folders like `Invoices/2026/November`. The folder layout for each type can be changed in Settings. Existing files are never overwritten.
- **Duplicate detection.** A file that was already uploaded is recognized by its content and linked to the existing document.
- **Search and history.** Search by vendor, number, file name or any text in the document. Filter by type, status and date, and sort by any column. Every step (upload, classification, correction, approval, error) is kept in a processing history.
- **Two ways in.** Upload in the browser (drag and drop, many files at once), or drop files into the `inbox/` folder and a watcher picks them up.

## Screenshots

| Dashboard | All documents |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![All documents](docs/screenshots/documents.png) |
| **Upload** | **Processing history** |
| ![Upload](docs/screenshots/upload.png) | ![Processing history](docs/screenshots/history.png) |

All screenshots use the synthetic demo documents from `docuflow samples`. No real company or person appears anywhere in this project.

## How it works

```mermaid
flowchart LR
    A[Upload or inbox folder] --> B[Validate<br/>type, size, integrity, duplicates]
    B --> C[Extract text<br/>pypdfium2 · DOCX · OCR + OpenCV]
    C --> D{Classify and extract fields}
    D -->|1st| E[Ollama<br/>free local AI]
    D -->|fallback| F[Rules mode]
    D -.->|optional| G[Claude API]
    E & F & G --> H[Validate<br/>formats, grounding, confidence]
    H --> I[Review queue]
    I -->|approve| J[Standard name<br/>category folder]
    I & J --> K[(Database<br/>SQLite or PostgreSQL)]
    K --> L[Dashboard and history]
```

Every step is logged. A document that cannot be read or classified is marked as failed with a clear reason, and can be retried.

### Project layout

| Path | Job |
|---|---|
| `src/docuflow/categories.py` | The single list of document types: their fields, naming rules, folders and keywords. The AI prompt and the review form are built from it |
| `src/docuflow/extract.py`, `preprocess.py` | File type detection, text extraction, OCR and image clean-up |
| `src/docuflow/classifiers/` | The swappable AI chain: `ollama.py`, `rules.py`, `claude.py` |
| `src/docuflow/validation.py`, `parsing.py` | Normalizes dates, amounts and currencies, and checks that every value appears in the text |
| `src/docuflow/pipeline.py` | Ingest, process, review, approve and reject |
| `src/docuflow/db/` | SQLAlchemy models and Alembic migrations |
| `src/docuflow/web/` | FastAPI app and JSON API (interactive docs at `/api/docs`) |
| `frontend/` | The web app: React, TypeScript and Tailwind CSS |
| `src/docuflow/watcher.py` | The inbox folder watcher |

### Design decisions

- **Free local AI by default.** Accounting documents are confidential. By default nothing leaves the computer: Ollama runs the model locally, and rules mode works with no AI at all. Claude is there for teams that want the highest accuracy on messy scans and accept a cloud service.
- **pypdfium2 instead of PyMuPDF.** PyMuPDF is licensed under the AGPL, which does not fit this MIT-licensed project. pypdfium2 (Apache/BSD) reads text and renders page previews just as well.
- **Review before filing.** Wrong filing in accounting is expensive. The default is a human check of every document, made as fast as possible with keyboard shortcuts (J/K to move, Ctrl+Enter to approve).
- **One source of truth for document types.** Adding a field or a type means editing `categories.py`. The prompt, validation, review form and naming all follow.

## Quick start

### Option 1: Docker (easiest)

```bash
git clone https://github.com/buds404/docsorter.git
cd docsorter
docker compose up -d
docker compose exec ollama ollama pull llama3.2   # one-time model download (about 2 GB)
```

Open **http://localhost:8000** and drop in some documents. Files dropped into `data/inbox/` are processed too.

### Option 2: Python

Requirements: Python 3.11+ and Node.js 22 (to build the web app). For scans and photos install [Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html), and for the local AI install [Ollama](https://ollama.com/download). Both are optional, because rules mode works without them.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env

(cd frontend && npm ci && npm run build)   # build the web app

ollama pull llama3.2               # optional: free local AI

docuflow samples                   # create synthetic demo documents in data/inbox
docuflow serve                     # web app at http://127.0.0.1:8000
docuflow watch                     # or: keep watching the inbox folder
docuflow process data/inbox -v     # or: process a folder once from the command line
```

No AI installed? Set `DOCUFLOW_PROVIDERS=rules` to run fully offline with zero setup.

For frontend development, run `docuflow serve` and `npm run dev` in `frontend/` side by side. Vite forwards `/api` to the Python server.

## Configuration

All settings live in `.env`. See [`.env.example`](.env.example) for the full list.

| Setting | Default | What it does |
|---|---|---|
| `DOCUFLOW_PROVIDERS` | `ollama,rules` | AI chain, tried in order (`ollama`, `rules`, `claude`) |
| `DOCUFLOW_OLLAMA_MODEL` | `llama3.2` | Any Ollama model, such as `qwen2.5` or `mistral` |
| `DOCUFLOW_CONFIDENCE_THRESHOLD` | `0.8` | Results below this are marked low confidence |
| `DOCUFLOW_AUTO_APPROVE` | `false` | File confident results without a review |
| `DOCUFLOW_DATABASE_URL` | SQLite in the data folder | Any SQLAlchemy URL, such as PostgreSQL |
| `DOCUFLOW_KEEP_ORIGINALS` | `true` | Copy from the inbox instead of moving |
| `DOCUFLOW_REDACT_PII` | `true` | Mask personal data before text goes to a cloud AI |
| `DOCUFLOW_MAX_FILE_MB` | `20` | Upload size limit per file |
| `DOCUFLOW_API_TOKEN` | *(none)* | Requires a token for the web app and API. Set this before exposing the app beyond localhost |

## Security and privacy

- **Local first:** the default AI runs on your machine, and the server only listens on `127.0.0.1`.
- **No secrets in code:** keys come from the environment or `.env`, which is git-ignored. They are never logged, returned by the API or shown in the app.
- **Untrusted files are handled carefully:**
  - The file type is checked from its content, not its extension, and the file is opened once to confirm it is not damaged. A renamed `.exe` is rejected.
  - Uploads are streamed to disk with a hard size limit.
  - ZIP-bomb checks for Word files, a page limit for PDFs and decompression-bomb protection for images.
  - Files wait in a private staging folder under random names until they are approved.
  - File names typed by users are sanitized, the extension always matches the real file type, and every write is confined to the output folder, which blocks path traversal.
- **Web hardening:** CSRF tokens on every change, a Host header allow-list (blocks DNS rebinding), a strict Content-Security-Policy, anti-framing headers, downloads served as attachments, and an optional API token.
- **Prompt-injection aware:** document text is treated as data, and AI output must match a strict schema. Values that do not appear in the document are flagged.
- **Personal data:** text sent to a cloud AI is redacted first (emails, card and account numbers, SSNs and passport numbers). Error messages never include document contents. Extracted page text is stored in the local database so it can be searched and reviewed. It stays on your machine.
- **Container:** runs as a non-root user with a read-only filesystem, all capabilities dropped and `no-new-privileges`. Ollama is not exposed to the host.

## Testing

```bash
pytest                              # backend: 91 tests, no network or AI needed
ruff check . && ruff format --check .
cd frontend && npm run typecheck && npm test
```

The tests run on synthetic documents (`docuflow samples`): text PDFs, a two-page bank statement, a skewed receipt photo, a scanned invoice rotated 90 degrees, a Word expense report and a plain note. They cover extraction and OCR, classification and field grounding, naming and storage safety, the full review workflow, the API's security controls, provider fallback, the folder watcher and the v1 import. GitHub Actions runs the backend on Python 3.11 to 3.13, the frontend checks, and a Docker build with a smoke test.

## Optional: Claude API

For the highest accuracy on messy documents:

```bash
pip install -e ".[claude]"
# in .env:
DOCUFLOW_PROVIDERS=claude,ollama,rules
ANTHROPIC_API_KEY=...
```

Personal data is redacted before any text is sent, and only the text is sent, never the file. If the API is unavailable, DocuFlow AI falls back to the next provider automatically.

## Upgrading from DocSorter v1

- Your existing `DOCSORTER_*` settings keep working. Each one is used when the matching `DOCUFLOW_*` setting is not set.
- On first start, the v1 history (`data/docsorter.db`) is imported once, read-only. Files already organized by v1 are listed as filed, at their v1 location. Documents that were waiting for review are copied into the new review queue.
- Contracts, resumes and ID documents from v1 are listed under "Other".
- New documents are filed under `data/Documents/`. The v1 `organized/` folder is left untouched.

## Roadmap

- [ ] Google Drive storage adapter (the `Storage` interface is ready)
- [ ] Export to CSV or accounting software
- [ ] Email inbox ingestion
- [ ] Accuracy report against a labelled test set

## License

MIT
