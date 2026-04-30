# Invoice Processing Agent

An agentic AI pipeline that extracts structured data from invoice PDFs and loads it to Google Sheets, simulating accounts payable automation for portfolio companies.

## Business Case

Accounts payable teams at mid-market software companies process hundreds of invoices monthly. Manual data entry costs ~£15-25 per invoice when factoring in time, error correction, and duplicate payments. This pipeline demonstrates how AI agents can reduce that to near-zero marginal cost while maintaining auditability through human-in-the-loop escalation.

## Architecture

The system uses a **state machine** that routes documents through four specialised agents. Each agent makes autonomous decisions — classify, extract, validate, or escalate — rather than following a fixed linear path.

```
CLASSIFY → EXTRACT → VALIDATE → LOAD → Google Sheets
   |           ↑          |                  ↑
   |           └── RETRY ←┘                  |
   |                                         |
   └──────── HUMAN_REVIEW ──────────────────→┘
```

### Agent 1 — Classifier
Receives the raw PDF. Uses Claude's vision API to determine document type (invoice, credit note, receipt, unknown). If the document isn't an invoice or confidence is below threshold, it routes directly to human review rather than wasting extraction tokens.

### Agent 2 — Extractor
Sends the PDF to Claude's vision API with a structured extraction prompt. Returns vendor details, line items, tax calculations, and totals — each with a per-field confidence score. On retry, receives the specific validation errors from the previous attempt to guide re-extraction.

### Agent 3 — Validator
Runs nine deterministic business-logic checks:
- Line items sum to subtotal
- Tax calculation matches stated tax amount
- Subtotal + tax = total
- Date sanity (not future-dated, not stale)
- Due date after invoice date
- Duplicate invoice number detection
- Per-field confidence thresholds
- Tax rate plausibility (known regional rates)
- Positive total amount

When validation fails, the orchestrator retries extraction with error context (up to N attempts) before escalating to human review.

### Agent 4 — Loader
Writes validated data to Google Sheets with a full audit trail: timestamp, status, confidence scores, which checks passed/failed, and extraction notes. Every row is traceable.

## What Makes This Agentic

A script calls an API and returns JSON. An agent **makes decisions**:

- The classifier decides whether to proceed or escalate
- The extractor adapts its prompting strategy on retry based on prior failures
- The validator decides between approve, retry, or escalate based on business rules
- The orchestrator tracks state and routes between agents non-linearly

## Setup

### Prerequisites
- Python 3.11+
- Anthropic API key ([console.anthropic.com](https://console.anthropic.com))
- Google Cloud project with Sheets API + Drive API enabled
- Service account credentials (JSON key file)

### Installation

```bash
git clone https://github.com/YOUR_USERNAME/invoice-agent.git
cd invoice-agent
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Windows Quick Start

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Configuration

```bash
cp .env.example .env
```

Edit `.env` with your credentials:
- `ANTHROPIC_API_KEY`: Your Claude API key
- `GOOGLE_SHEETS_CREDENTIALS_PATH`: Path to service account JSON
- `GOOGLE_SHEET_ID`: The ID from your Google Sheet URL (the long string between `/d/` and `/edit`)
- `CONFIDENCE_THRESHOLD`: Minimum confidence to auto-approve (default 0.7)
- `MAX_RETRIES`: Extraction retry attempts before escalating (default 2)

Share your Google Sheet with the service account email as an Editor.

### Usage

```bash
# Process all PDFs in a directory
python main.py sample_invoices/

# Process a single file
python main.py sample_invoices/invoice_001.pdf
```

## Test Invoice Design

The `sample_invoices/` directory contains engineered test cases:

| File | Tests |
|------|-------|
| `invoice_clean.pdf` | Happy path — all fields clear, correct totals |
| `invoice_multi_line.pdf` | Multiple line items with tax calculation |
| `invoice_wrong_total.pdf` | Deliberately incorrect total — validator should catch |
| `invoice_low_quality.pdf` | Poor scan quality — tests confidence scoring |
| `credit_note.pdf` | Not an invoice — classifier should route to review |
| `invoice_duplicate.pdf` | Same invoice number as another — tests dedup |
| `invoice_foreign.pdf` | Non-GBP currency, non-UK tax rate |
| `invoice_no_tax.pdf` | Zero-rated invoice — tests edge case handling |

## Stack

- **Python 3.11** — no frameworks, raw state machine
- **Anthropic Claude API** — vision-based extraction (no OCR dependency)
- **Pydantic v2** — schema validation and serialisation
- **gspread** — Google Sheets integration
- **python-dotenv** — environment management

## Cost

Processing one invoice costs approximately $0.01-0.03 in API calls (two Claude calls: classify + extract, with occasional retries). At scale, 1,000 invoices/month ≈ $10-30.
