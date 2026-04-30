from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum


class DocumentType(str, Enum):
    INVOICE = "invoice"
    CREDIT_NOTE = "credit_note"
    RECEIPT = "receipt"
    UNKNOWN = "unknown"


class ClassificationResult(BaseModel):
    document_type: DocumentType
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str


class LineItem(BaseModel):
    description: str
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    total: float
    confidence: float = Field(ge=0.0, le=1.0)


class ExtractedInvoice(BaseModel):
    vendor_name: str
    vendor_address: Optional[str] = None
    invoice_number: str
    invoice_date: str
    due_date: Optional[str] = None
    currency: str = "GBP"
    line_items: list[LineItem] = []
    subtotal: Optional[float] = None
    tax_rate: Optional[float] = None
    tax_amount: Optional[float] = None
    total_amount: float
    # Per-field confidence scores
    field_confidences: dict[str, float] = {}
    overall_confidence: float = Field(ge=0.0, le=1.0)
    extraction_notes: str = ""


class ValidationResult(BaseModel):
    is_valid: bool
    checks_passed: list[str] = []
    checks_failed: list[str] = []
    warnings: list[str] = []
    suggested_fixes: str = ""


class ProcessingStatus(str, Enum):
    APPROVED = "approved"
    NEEDS_REVIEW = "needs_review"
    REJECTED = "rejected"
    DUPLICATE = "duplicate"


class ProcessedInvoice(BaseModel):
    filename: str
    document_type: DocumentType
    classification_confidence: float
    extracted_data: Optional[ExtractedInvoice] = None
    validation: Optional[ValidationResult] = None
    status: ProcessingStatus
    review_reason: Optional[str] = None
