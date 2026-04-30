import anthropic
import base64
import json
from schemas.invoice import ExtractedInvoice
from config import ANTHROPIC_API_KEY, MODEL

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

EXTRACTION_PROMPT = """You are a precise invoice data extractor for an accounts payable system.

Extract all structured data from this invoice document. Be meticulous.

For EVERY field, assign a confidence score (0.0-1.0):
- 1.0 = clearly printed, unambiguous
- 0.7-0.9 = readable but slightly unclear (e.g. poor scan quality)  
- 0.5-0.7 = partially visible or ambiguous
- Below 0.5 = guessing / not found

Respond in JSON only, no other text:
{
    "vendor_name": "string",
    "vendor_address": "string or null",
    "invoice_number": "string",
    "invoice_date": "YYYY-MM-DD",
    "due_date": "YYYY-MM-DD or null",
    "currency": "3-letter code e.g. GBP, USD, EUR",
    "line_items": [
        {
            "description": "string",
            "quantity": number or null,
            "unit_price": number or null,
            "total": number,
            "confidence": 0.0 to 1.0
        }
    ],
    "subtotal": number or null,
    "tax_rate": number or null (as percentage e.g. 20.0),
    "tax_amount": number or null,
    "total_amount": number,
    "field_confidences": {
        "vendor_name": 0.0 to 1.0,
        "invoice_number": 0.0 to 1.0,
        "invoice_date": 0.0 to 1.0,
        "total_amount": 0.0 to 1.0,
        "line_items": 0.0 to 1.0
    },
    "overall_confidence": 0.0 to 1.0,
    "extraction_notes": "Any issues encountered during extraction"
}"""


RETRY_PROMPT_TEMPLATE = """You are a precise invoice data extractor. A previous extraction attempt had validation errors.

PREVIOUS ERRORS:
{errors}

PREVIOUS EXTRACTION (for reference):
{previous_extraction}

Please re-examine the document carefully, paying special attention to the fields that caused errors. 
Correct any mistakes and re-extract all data.

Respond in the same JSON format as before:
{schema_reminder}"""


def extract_invoice(pdf_path: str, retry_context: dict | None = None) -> ExtractedInvoice:
    """Extract structured invoice data using Claude's vision API.
    
    If retry_context is provided, includes previous errors to guide re-extraction.
    """
    with open(pdf_path, "rb") as f:
        pdf_data = base64.standard_b64encode(f.read()).decode("utf-8")

    if retry_context:
        prompt_text = RETRY_PROMPT_TEMPLATE.format(
            errors=json.dumps(retry_context["errors"], indent=2),
            previous_extraction=json.dumps(retry_context["previous_data"], indent=2),
            schema_reminder=EXTRACTION_PROMPT.split("Respond in JSON only, no other text:\n")[1],
        )
    else:
        prompt_text = EXTRACTION_PROMPT

    message = client.messages.create(
        model=MODEL,
        max_tokens=4096,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "document",
                        "source": {
                            "type": "base64",
                            "media_type": "application/pdf",
                            "data": pdf_data,
                        },
                    },
                    {
                        "type": "text",
                        "text": prompt_text,
                    },
                ],
            }
        ],
    )

    raw = message.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    data = json.loads(raw)
    return ExtractedInvoice(**data)
