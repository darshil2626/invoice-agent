import anthropic
import base64
import json
from schemas.invoice import ClassificationResult
from config import ANTHROPIC_API_KEY, MODEL

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

CLASSIFICATION_PROMPT = """You are a document classifier for an accounts payable department.

Examine this document and classify it as one of:
- "invoice": A request for payment from a vendor/supplier
- "credit_note": A document reducing the amount owed to a vendor
- "receipt": Proof of payment already made
- "unknown": Cannot determine document type

Respond in JSON only, no other text:
{
    "document_type": "invoice|credit_note|receipt|unknown",
    "confidence": 0.0 to 1.0,
    "reasoning": "Brief explanation of classification decision"
}"""


def classify_document(pdf_path: str) -> ClassificationResult:
    """Classify a PDF document by type using Claude's vision API."""
    with open(pdf_path, "rb") as f:
        pdf_data = base64.standard_b64encode(f.read()).decode("utf-8")

    message = client.messages.create(
        model=MODEL,
        max_tokens=512,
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
                        "text": CLASSIFICATION_PROMPT,
                    },
                ],
            }
        ],
    )

    raw = message.content[0].text.strip()
    # Strip markdown fences if present
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    data = json.loads(raw)
    return ClassificationResult(**data)
