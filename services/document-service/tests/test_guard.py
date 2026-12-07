import pytest

from app.guard import DocumentValidationError, validate_document

META = {
    "doc_id": "abcdef123456",
    "doc_type": "PAYMENT_RECEIPT",
    "schema_version": "1.0",
    "tenant_id": "acme-insurance",
    "title": "Payment Receipt POL-2026-1A2B3C4D",
    "language": "en-IN",
    "visibility": "PRIVATE",
    "customer_user_id": "user-1",
    "product_code": "TERM_LIFE",
    "policy_number": "POL-2026-1A2B3C4D",
    "quote_id": None,
    "version": 1,
    "generated_at": "2026-12-01T00:00:00+00:00",
    "source_event_id": "e1",
    "source_event_type": "payment.succeeded",
}
GOOD = "---\nx: 1\n---\n# Payment Receipt POL-2026-1A2B3C4D\n\n## Summary\nok\n\n## Payment Details\nok\n"


def test_valid_document_passes():
    validate_document("PAYMENT_RECEIPT", META, GOOD)


@pytest.mark.parametrize(
    "meta,md",
    [
        ({**META, "language": "fr"}, GOOD),
        ({**META, "policy_number": "bad"}, GOOD),
        ({**META, "visibility": "PUBLIC"}, GOOD),  # public with an owner
        ({**META, "extra": 1}, GOOD),
        (META, GOOD.replace("## Payment Details", "## Details")),
        (META, GOOD + "\n## Extra\n"),
        (META, GOOD.replace("ok", "{{ missing }}", 1)),
        (META, GOOD.replace("ok", "None", 1)),
        (META, GOOD.replace("---\nx: 1\n---\n", "")),
        (META, GOOD.replace("# Payment Receipt", "# Other")),
    ],
)
def test_ac_doc_04_guard_rejects(meta, md):
    with pytest.raises(DocumentValidationError):
        validate_document("PAYMENT_RECEIPT", meta, md)
