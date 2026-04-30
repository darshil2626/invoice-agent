"""
Generate sample invoice PDFs for testing the agent pipeline.

Each PDF is designed to test a specific agent capability:
- Clean invoice: happy path
- Multi-line: complex extraction
- Wrong total: validator should catch arithmetic error
- Credit note: classifier should route differently
- Duplicate: dedup detection
- Foreign currency: non-GBP handling
- No tax: zero-rated edge case

Run: pip install fpdf2 && python generate_samples.py
"""

from fpdf import FPDF
from pathlib import Path

OUTPUT_DIR = Path("sample_invoices")
OUTPUT_DIR.mkdir(exist_ok=True)


def make_invoice_pdf(
    filename: str,
    vendor_name: str,
    vendor_address: str,
    invoice_number: str,
    invoice_date: str,
    due_date: str,
    currency: str,
    line_items: list[dict],
    tax_rate: float | None,
    override_total: float | None = None,
    doc_title: str = "INVOICE",
    notes: str = "",
):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    # Header
    pdf.set_font("Helvetica", "B", 24)
    pdf.cell(0, 15, doc_title, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)

    # Vendor info
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 6, vendor_name, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    for line in vendor_address.split("\n"):
        pdf.cell(0, 5, line, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(8)

    # Invoice meta
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(40, 6, "Invoice Number:", new_x="RIGHT")
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, invoice_number, new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 10)
    pdf.cell(40, 6, "Invoice Date:", new_x="RIGHT")
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, invoice_date, new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 10)
    pdf.cell(40, 6, "Due Date:", new_x="RIGHT")
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, due_date, new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 10)
    pdf.cell(40, 6, "Currency:", new_x="RIGHT")
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, currency, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(10)

    # Table header
    pdf.set_fill_color(40, 40, 40)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(80, 8, "Description", fill=True)
    pdf.cell(25, 8, "Qty", align="R", fill=True)
    pdf.cell(35, 8, "Unit Price", align="R", fill=True)
    pdf.cell(35, 8, "Total", align="R", fill=True, new_x="LMARGIN", new_y="NEXT")

    # Table rows
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "", 9)
    subtotal = 0.0
    for i, item in enumerate(line_items):
        bg = (245, 245, 245) if i % 2 == 0 else (255, 255, 255)
        pdf.set_fill_color(*bg)
        line_total = item["qty"] * item["unit_price"]
        subtotal += line_total
        pdf.cell(80, 7, item["description"], fill=True)
        pdf.cell(25, 7, str(item["qty"]), align="R", fill=True)
        pdf.cell(35, 7, f"{item['unit_price']:.2f}", align="R", fill=True)
        pdf.cell(35, 7, f"{line_total:.2f}", align="R", fill=True, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(5)

    # Totals
    pdf.set_font("Helvetica", "", 10)
    x_label = 120

    pdf.set_x(x_label)
    pdf.cell(35, 7, "Subtotal:", align="R")
    pdf.cell(35, 7, f"{currency} {subtotal:.2f}", align="R", new_x="LMARGIN", new_y="NEXT")

    if tax_rate is not None and tax_rate > 0:
        tax_amount = round(subtotal * (tax_rate / 100), 2)
        pdf.set_x(x_label)
        pdf.cell(35, 7, f"Tax ({tax_rate:.0f}%):", align="R")
        pdf.cell(35, 7, f"{currency} {tax_amount:.2f}", align="R", new_x="LMARGIN", new_y="NEXT")
    else:
        tax_amount = 0.0

    total = override_total if override_total is not None else round(subtotal + tax_amount, 2)

    pdf.set_font("Helvetica", "B", 12)
    pdf.set_x(x_label)
    pdf.cell(35, 10, "TOTAL:", align="R")
    pdf.cell(35, 10, f"{currency} {total:.2f}", align="R", new_x="LMARGIN", new_y="NEXT")

    if notes:
        pdf.ln(10)
        pdf.set_font("Helvetica", "I", 9)
        pdf.multi_cell(0, 5, notes)

    output_path = OUTPUT_DIR / filename
    pdf.output(str(output_path))
    print(f"  Created: {output_path}")


def main():
    print("Generating sample invoices...\n")

    # 1. Clean invoice — happy path
    make_invoice_pdf(
        filename="invoice_clean.pdf",
        vendor_name="Acme Software Ltd",
        vendor_address="42 Innovation Drive\nLondon EC2A 4NE\nUnited Kingdom",
        invoice_number="INV-2025-0042",
        invoice_date="2025-03-15",
        due_date="2025-04-14",
        currency="GBP",
        line_items=[
            {"description": "SaaS Platform License (Annual)", "qty": 1, "unit_price": 2400.00},
            {"description": "Premium Support Package", "qty": 1, "unit_price": 600.00},
        ],
        tax_rate=20.0,
    )

    # 2. Multi-line items
    make_invoice_pdf(
        filename="invoice_multi_line.pdf",
        vendor_name="Globex Consulting Group",
        vendor_address="88 Finsbury Pavement\nLondon EC2A 1RS",
        invoice_number="GCG-7891",
        invoice_date="2025-02-28",
        due_date="2025-03-30",
        currency="GBP",
        line_items=[
            {"description": "Strategy Workshop (2 days)", "qty": 2, "unit_price": 1500.00},
            {"description": "Market Analysis Report", "qty": 1, "unit_price": 3200.00},
            {"description": "Competitive Benchmarking", "qty": 1, "unit_price": 1800.00},
            {"description": "Executive Presentation Prep", "qty": 3, "unit_price": 450.00},
            {"description": "Travel Expenses (London-Manchester)", "qty": 1, "unit_price": 287.50},
        ],
        tax_rate=20.0,
    )

    # 3. Wrong total — validator should catch this
    make_invoice_pdf(
        filename="invoice_wrong_total.pdf",
        vendor_name="DataFlow Analytics",
        vendor_address="15 Tech Park\nCambridge CB1 2FD",
        invoice_number="DFA-0553",
        invoice_date="2025-03-01",
        due_date="2025-03-31",
        currency="GBP",
        line_items=[
            {"description": "Data Pipeline Setup", "qty": 1, "unit_price": 4500.00},
            {"description": "ETL Configuration (per hour)", "qty": 12, "unit_price": 150.00},
        ],
        tax_rate=20.0,
        override_total=9999.99,  # Deliberately wrong
        notes="Note: This invoice contains a deliberate total error for testing.",
    )

    # 4. Credit note — classifier should NOT treat as invoice
    make_invoice_pdf(
        filename="credit_note.pdf",
        vendor_name="Acme Software Ltd",
        vendor_address="42 Innovation Drive\nLondon EC2A 4NE\nUnited Kingdom",
        invoice_number="CN-2025-0008",
        invoice_date="2025-03-20",
        due_date="2025-04-19",
        currency="GBP",
        line_items=[
            {"description": "Refund: Unused license months (3)", "qty": 3, "unit_price": 200.00},
        ],
        tax_rate=20.0,
        doc_title="CREDIT NOTE",
        notes="This credit note is issued against invoice INV-2025-0042.",
    )

    # 5. Duplicate invoice number (same as #1)
    make_invoice_pdf(
        filename="invoice_duplicate.pdf",
        vendor_name="Acme Software Ltd",
        vendor_address="42 Innovation Drive\nLondon EC2A 4NE\nUnited Kingdom",
        invoice_number="INV-2025-0042",  # Same as invoice_clean
        invoice_date="2025-03-15",
        due_date="2025-04-14",
        currency="GBP",
        line_items=[
            {"description": "SaaS Platform License (Annual)", "qty": 1, "unit_price": 2400.00},
            {"description": "Premium Support Package", "qty": 1, "unit_price": 600.00},
        ],
        tax_rate=20.0,
    )

    # 6. Foreign currency — EUR, German vendor
    make_invoice_pdf(
        filename="invoice_foreign.pdf",
        vendor_name="Schmidt & Weber GmbH",
        vendor_address="Friedrichstrasse 123\n10117 Berlin\nGermany",
        invoice_number="SW-DE-2025-114",
        invoice_date="2025-03-10",
        due_date="2025-04-09",
        currency="EUR",
        line_items=[
            {"description": "Cloud Infrastructure Audit", "qty": 1, "unit_price": 5500.00},
            {"description": "Security Compliance Review", "qty": 1, "unit_price": 3200.00},
        ],
        tax_rate=19.0,  # German VAT
    )

    # 7. No tax — zero-rated
    make_invoice_pdf(
        filename="invoice_no_tax.pdf",
        vendor_name="OpenSource Hosting Inc",
        vendor_address="100 Market Street\nSan Francisco, CA 94105\nUSA",
        invoice_number="OSH-29481",
        invoice_date="2025-03-05",
        due_date="2025-04-04",
        currency="USD",
        line_items=[
            {"description": "Dedicated Server (Monthly)", "qty": 1, "unit_price": 299.00},
            {"description": "Bandwidth Overage (500GB)", "qty": 500, "unit_price": 0.08},
        ],
        tax_rate=None,
        notes="B2B export - zero-rated for VAT purposes.",
    )

    # 8. Large invoice with many items
    make_invoice_pdf(
        filename="invoice_large.pdf",
        vendor_name="Enterprise Solutions Plc",
        vendor_address="1 Canada Square\nCanary Wharf\nLondon E14 5AB",
        invoice_number="ESP-2025-00312",
        invoice_date="2025-01-31",
        due_date="2025-03-02",
        currency="GBP",
        line_items=[
            {"description": "ERP Module: Finance", "qty": 1, "unit_price": 12000.00},
            {"description": "ERP Module: HR", "qty": 1, "unit_price": 8500.00},
            {"description": "ERP Module: Supply Chain", "qty": 1, "unit_price": 9200.00},
            {"description": "Implementation (per day)", "qty": 15, "unit_price": 1200.00},
            {"description": "Data Migration", "qty": 1, "unit_price": 4500.00},
            {"description": "User Training (per session)", "qty": 8, "unit_price": 350.00},
            {"description": "12-Month Support Contract", "qty": 1, "unit_price": 6000.00},
        ],
        tax_rate=20.0,
    )

    print(f"\nDone. {len(list(OUTPUT_DIR.glob('*.pdf')))} invoices in {OUTPUT_DIR}/")


if __name__ == "__main__":
    main()
