import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime
from schemas.invoice import ProcessedInvoice
from config import GOOGLE_SHEETS_CREDENTIALS_PATH, GOOGLE_SHEET_ID

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

HEADERS = [
    "Timestamp",
    "Filename",
    "Status",
    "Review Reason",
    "Document Type",
    "Classification Confidence",
    "Vendor Name",
    "Invoice Number",
    "Invoice Date",
    "Due Date",
    "Currency",
    "Subtotal",
    "Tax Rate (%)",
    "Tax Amount",
    "Total Amount",
    "Line Items Count",
    "Overall Extraction Confidence",
    "Checks Passed",
    "Checks Failed",
    "Warnings",
    "Extraction Notes",
]


def _get_sheet() -> gspread.Spreadsheet:
    creds = Credentials.from_service_account_file(GOOGLE_SHEETS_CREDENTIALS_PATH, scopes=SCOPES)
    gc = gspread.authorize(creds)
    return gc.open_by_key(GOOGLE_SHEET_ID)


def ensure_headers(worksheet: gspread.Worksheet) -> None:
    """Add headers if the sheet is empty."""
    existing = worksheet.row_values(1)
    if not existing:
        worksheet.append_row(HEADERS, value_input_option="RAW")


def load_to_sheets(result: ProcessedInvoice) -> str:
    """Write a processed invoice to Google Sheets. Returns the row number written."""
    spreadsheet = _get_sheet()

    # Use first worksheet
    worksheet = spreadsheet.sheet1
    ensure_headers(worksheet)

    inv = result.extracted_data
    val = result.validation

    row = [
        datetime.now().isoformat(),
        result.filename,
        result.status.value,
        result.review_reason or "",
        result.document_type.value,
        f"{result.classification_confidence:.2f}",
        inv.vendor_name if inv else "",
        inv.invoice_number if inv else "",
        inv.invoice_date if inv else "",
        inv.due_date or "" if inv else "",
        inv.currency if inv else "",
        f"{inv.subtotal:.2f}" if inv and inv.subtotal is not None else "",
        f"{inv.tax_rate:.1f}" if inv and inv.tax_rate is not None else "",
        f"{inv.tax_amount:.2f}" if inv and inv.tax_amount is not None else "",
        f"{inv.total_amount:.2f}" if inv else "",
        str(len(inv.line_items)) if inv else "0",
        f"{inv.overall_confidence:.2f}" if inv else "",
        "; ".join(val.checks_passed) if val else "",
        "; ".join(val.checks_failed) if val else "",
        "; ".join(val.warnings) if val else "",
        inv.extraction_notes if inv else "",
    ]

    worksheet.append_row(row, value_input_option="RAW")
    row_count = len(worksheet.get_all_values())
    return f"Row {row_count}"
