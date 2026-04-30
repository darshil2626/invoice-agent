"""
Invoice Processing Agent — Orchestrator

State machine that routes documents through:
    CLASSIFY → EXTRACT → VALIDATE → LOAD
                  ↑          |
                  └── RETRY ←┘  (re-extract with error context if validation fails)

Any stage can route to HUMAN_REVIEW if confidence is below threshold.
"""

import sys
import os
import json
from pathlib import Path
from enum import Enum

from agents.classifier import classify_document
from agents.extractor import extract_invoice
from agents.validator import validate_invoice, reset_duplicate_tracker
from loader.sheets import load_to_sheets
from schemas.invoice import (
    DocumentType,
    ProcessedInvoice,
    ProcessingStatus,
)
from config import CONFIDENCE_THRESHOLD, MAX_RETRIES


class State(str, Enum):
    CLASSIFY = "classify"
    EXTRACT = "extract"
    VALIDATE = "validate"
    RETRY = "retry"
    LOAD = "load"
    HUMAN_REVIEW = "human_review"
    DONE = "done"


def log(state: str, msg: str) -> None:
    print(f"  [{state.upper():^14}] {msg}")


def process_invoice(pdf_path: str) -> ProcessedInvoice:
    """Process a single invoice PDF through the full agent pipeline."""

    filename = Path(pdf_path).name
    state = State.CLASSIFY
    retry_count = 0
    retry_context = None

    # Data accumulated across stages
    classification = None
    extracted = None
    validation = None
    review_reason = None

    print(f"\n{'='*60}")
    print(f"  Processing: {filename}")
    print(f"{'='*60}")

    while state != State.DONE:

        # ── CLASSIFY ──────────────────────────────────────────────
        if state == State.CLASSIFY:
            log(state, "Sending to classifier agent...")
            classification = classify_document(pdf_path)
            log(state, f"Type: {classification.document_type.value} "
                       f"(confidence: {classification.confidence:.2f})")
            log(state, f"Reasoning: {classification.reasoning}")

            # Decision: is this an invoice?
            if classification.document_type != DocumentType.INVOICE:
                log(state, "Not an invoice — routing to review.")
                review_reason = (
                    f"Document classified as {classification.document_type.value} "
                    f"(confidence: {classification.confidence:.2f}): {classification.reasoning}"
                )
                state = State.HUMAN_REVIEW
            elif classification.confidence < CONFIDENCE_THRESHOLD:
                log(state, "Low classification confidence — routing to review.")
                review_reason = (
                    f"Classification confidence {classification.confidence:.2f} "
                    f"below threshold {CONFIDENCE_THRESHOLD}"
                )
                state = State.HUMAN_REVIEW
            else:
                state = State.EXTRACT

        # ── EXTRACT ───────────────────────────────────────────────
        elif state == State.EXTRACT:
            log(state, "Sending to extractor agent...")
            extracted = extract_invoice(pdf_path, retry_context=retry_context)
            log(state, f"Vendor: {extracted.vendor_name}")
            log(state, f"Invoice #: {extracted.invoice_number}")
            log(state, f"Total: {extracted.currency} {extracted.total_amount:.2f}")
            log(state, f"Overall confidence: {extracted.overall_confidence:.2f}")

            # Decision: is extraction confidence acceptable?
            if extracted.overall_confidence < CONFIDENCE_THRESHOLD:
                log(state, "Low extraction confidence — routing to review.")
                review_reason = (
                    f"Extraction confidence {extracted.overall_confidence:.2f} "
                    f"below threshold {CONFIDENCE_THRESHOLD}"
                )
                state = State.HUMAN_REVIEW
            else:
                state = State.VALIDATE

        # ── VALIDATE ──────────────────────────────────────────────
        elif state == State.VALIDATE:
            log(state, "Running validation checks...")
            validation = validate_invoice(extracted)

            for check in validation.checks_passed:
                log(state, f"  ✓ {check}")
            for check in validation.checks_failed:
                log(state, f"  ✗ {check}")
            for warn in validation.warnings:
                log(state, f"  ⚠ {warn}")

            # Decision: did validation pass?
            if validation.is_valid:
                log(state, "All checks passed.")
                state = State.LOAD
            elif retry_count < MAX_RETRIES:
                log(state, f"Validation failed — retrying extraction ({retry_count + 1}/{MAX_RETRIES})")
                state = State.RETRY
            else:
                log(state, f"Validation failed after {MAX_RETRIES} retries — routing to review.")
                review_reason = (
                    f"Validation failed after {MAX_RETRIES} retries. "
                    f"Failures: {'; '.join(validation.checks_failed)}"
                )
                state = State.HUMAN_REVIEW

        # ── RETRY ─────────────────────────────────────────────────
        elif state == State.RETRY:
            retry_count += 1
            retry_context = {
                "errors": validation.checks_failed,
                "previous_data": extracted.model_dump(),
            }
            log(state, f"Re-extracting with error context (attempt {retry_count})...")
            state = State.EXTRACT

        # ── HUMAN REVIEW ──────────────────────────────────────────
        elif state == State.HUMAN_REVIEW:
            log(state, f"Flagged: {review_reason}")
            state = State.LOAD

        # ── LOAD ──────────────────────────────────────────────────
        elif state == State.LOAD:
            # Determine final status
            if review_reason:
                status = ProcessingStatus.NEEDS_REVIEW
            elif validation and not validation.is_valid:
                status = ProcessingStatus.REJECTED
            else:
                status = ProcessingStatus.APPROVED

            result = ProcessedInvoice(
                filename=filename,
                document_type=classification.document_type if classification else DocumentType.UNKNOWN,
                classification_confidence=classification.confidence if classification else 0.0,
                extracted_data=extracted,
                validation=validation,
                status=status,
                review_reason=review_reason,
            )

            log(state, f"Status: {status.value}")
            log(state, "Writing to Google Sheets...")

            try:
                row_ref = load_to_sheets(result)
                log(state, f"Written to {row_ref}")
            except Exception as e:
                log(state, f"ERROR writing to Sheets: {e}")
                log(state, "Dumping result to stdout as fallback:")
                print(json.dumps(result.model_dump(), indent=2, default=str))

            state = State.DONE

    print(f"\n{'='*60}")
    print(f"  Finished: {filename} → {result.status.value}")
    print(f"{'='*60}\n")
    return result


def main():
    """Process all PDFs in a directory or a single file."""
    if len(sys.argv) < 2:
        print("Usage: python main.py <pdf_path_or_directory>")
        print("  python main.py sample_invoices/         # process all PDFs in folder")
        print("  python main.py sample_invoices/test.pdf  # process single file")
        sys.exit(1)

    target = sys.argv[1]
    reset_duplicate_tracker()

    if os.path.isdir(target):
        pdfs = sorted(Path(target).glob("*.pdf"))
        if not pdfs:
            print(f"No PDF files found in {target}")
            sys.exit(1)
        print(f"\nFound {len(pdfs)} PDF(s) to process.\n")
        results = []
        for pdf in pdfs:
            result = process_invoice(str(pdf))
            results.append(result)

        # Summary
        print("\n" + "=" * 60)
        print("  BATCH SUMMARY")
        print("=" * 60)
        approved = sum(1 for r in results if r.status == ProcessingStatus.APPROVED)
        review = sum(1 for r in results if r.status == ProcessingStatus.NEEDS_REVIEW)
        rejected = sum(1 for r in results if r.status == ProcessingStatus.REJECTED)
        print(f"  Approved:     {approved}")
        print(f"  Needs Review: {review}")
        print(f"  Rejected:     {rejected}")
        print(f"  Total:        {len(results)}")
        print("=" * 60)
    else:
        process_invoice(target)


if __name__ == "__main__":
    main()
