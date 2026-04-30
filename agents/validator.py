from schemas.invoice import ExtractedInvoice, ValidationResult
from config import CONFIDENCE_THRESHOLD
from datetime import datetime


# Known vendors for duplicate/vendor validation (in production this would be a database)
KNOWN_VENDORS = {
    "acme corp", "globex corporation", "initech", "umbrella corp",
    "wayne enterprises", "stark industries",
}

# Track processed invoices for duplicate detection (in production: database)
_processed_invoice_numbers: set[str] = set()


def validate_invoice(invoice: ExtractedInvoice) -> ValidationResult:
    """Run all validation checks on extracted invoice data.
    
    This is where the agentic behaviour lives — the system makes
    real decisions about data quality rather than blindly trusting
    the extraction.
    """
    passed = []
    failed = []
    warnings = []
    fixes = []

    # --- Check 1: Line items sum to subtotal ---
    if invoice.line_items and invoice.subtotal is not None:
        computed_subtotal = sum(item.total for item in invoice.line_items)
        tolerance = 0.02  # 2p rounding tolerance
        if abs(computed_subtotal - invoice.subtotal) <= tolerance:
            passed.append(f"line_items_sum: {computed_subtotal:.2f} matches subtotal {invoice.subtotal:.2f}")
        else:
            failed.append(
                f"line_items_sum: computed {computed_subtotal:.2f} != stated subtotal {invoice.subtotal:.2f}"
            )
            fixes.append(f"Line items total to {computed_subtotal:.2f} but subtotal says {invoice.subtotal:.2f}.")

    # --- Check 2: Tax calculation is plausible ---
    if invoice.subtotal is not None and invoice.tax_amount is not None and invoice.tax_rate is not None:
        expected_tax = round(invoice.subtotal * (invoice.tax_rate / 100), 2)
        if abs(expected_tax - invoice.tax_amount) <= 0.02:
            passed.append(f"tax_calc: {invoice.tax_rate}% of {invoice.subtotal:.2f} = {expected_tax:.2f}")
        else:
            failed.append(
                f"tax_calc: {invoice.tax_rate}% of {invoice.subtotal:.2f} = {expected_tax:.2f}, "
                f"but invoice says {invoice.tax_amount:.2f}"
            )
            fixes.append(f"Tax calculation mismatch. Expected {expected_tax:.2f}, got {invoice.tax_amount:.2f}.")

    # --- Check 3: Subtotal + tax = total ---
    if invoice.subtotal is not None and invoice.tax_amount is not None:
        expected_total = round(invoice.subtotal + invoice.tax_amount, 2)
        if abs(expected_total - invoice.total_amount) <= 0.02:
            passed.append(f"total_check: {invoice.subtotal:.2f} + {invoice.tax_amount:.2f} = {invoice.total_amount:.2f}")
        else:
            failed.append(
                f"total_check: {invoice.subtotal:.2f} + {invoice.tax_amount:.2f} = {expected_total:.2f}, "
                f"but total says {invoice.total_amount:.2f}"
            )
            fixes.append(f"Total should be {expected_total:.2f}, stated as {invoice.total_amount:.2f}.")

    # --- Check 4: Date sanity ---
    try:
        inv_date = datetime.strptime(invoice.invoice_date, "%Y-%m-%d")
        if inv_date > datetime.now():
            warnings.append(f"date_future: Invoice date {invoice.invoice_date} is in the future")
        elif (datetime.now() - inv_date).days > 365:
            warnings.append(f"date_old: Invoice date {invoice.invoice_date} is over a year old")
        else:
            passed.append(f"date_sanity: {invoice.invoice_date} is reasonable")
    except ValueError:
        failed.append(f"date_parse: Could not parse date '{invoice.invoice_date}'")

    # --- Check 5: Due date after invoice date ---
    if invoice.due_date:
        try:
            due = datetime.strptime(invoice.due_date, "%Y-%m-%d")
            inv = datetime.strptime(invoice.invoice_date, "%Y-%m-%d")
            if due >= inv:
                passed.append("due_date_order: Due date is after invoice date")
            else:
                failed.append(f"due_date_order: Due {invoice.due_date} is before invoice {invoice.invoice_date}")
        except ValueError:
            warnings.append(f"due_date_parse: Could not parse due date '{invoice.due_date}'")

    # --- Check 6: Duplicate invoice number ---
    inv_key = f"{invoice.vendor_name.lower().strip()}|{invoice.invoice_number.strip()}"
    if inv_key in _processed_invoice_numbers:
        failed.append(f"duplicate: Invoice {invoice.invoice_number} from {invoice.vendor_name} already processed")
    else:
        _processed_invoice_numbers.add(inv_key)
        passed.append(f"duplicate_check: Invoice {invoice.invoice_number} is new")

    # --- Check 7: Confidence thresholds ---
    low_confidence_fields = {
        field: score
        for field, score in invoice.field_confidences.items()
        if score < CONFIDENCE_THRESHOLD
    }
    if low_confidence_fields:
        for field, score in low_confidence_fields.items():
            warnings.append(f"low_confidence: {field} = {score:.2f} (threshold: {CONFIDENCE_THRESHOLD})")
    else:
        passed.append("confidence_check: All fields above threshold")

    # --- Check 8: Tax rate plausibility by region ---
    common_tax_rates = {0, 5, 10, 12.5, 15, 17.5, 19, 20, 21, 23, 25}
    if invoice.tax_rate is not None and invoice.tax_rate not in common_tax_rates:
        warnings.append(
            f"unusual_tax_rate: {invoice.tax_rate}% is not a common rate. "
            f"Common: {sorted(common_tax_rates)}"
        )
    elif invoice.tax_rate is not None:
        passed.append(f"tax_rate_plausible: {invoice.tax_rate}% is a known rate")

    # --- Check 9: Total amount is positive ---
    if invoice.total_amount <= 0:
        failed.append(f"negative_total: Total amount {invoice.total_amount} is not positive")
    else:
        passed.append(f"positive_total: {invoice.total_amount:.2f} > 0")

    is_valid = len(failed) == 0
    return ValidationResult(
        is_valid=is_valid,
        checks_passed=passed,
        checks_failed=failed,
        warnings=warnings,
        suggested_fixes="\n".join(fixes) if fixes else "",
    )


def reset_duplicate_tracker():
    """Reset the in-memory duplicate tracker. Useful between test runs."""
    _processed_invoice_numbers.clear()
