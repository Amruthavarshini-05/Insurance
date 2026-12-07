"""Document type registry: the single place that defines the RAG document contract (BR-D1, BR-D2)."""

SCHEMA_VERSION = "1.0"

# Generated from domain events: fixed sections, in this order.
REQUIRED_SECTIONS: dict[str, list[str]] = {
    "QUOTE": ["Summary", "Cover Details", "Premium Breakdown", "Validity", "Next Steps"],
    "APPROVAL_NOTICE": ["Summary", "Decision", "Payment Due", "Next Steps"],
    "REJECTION_NOTICE": ["Summary", "Decision", "Reason", "Next Steps"],
    "PAYMENT_RECEIPT": ["Summary", "Payment Details"],
    "POLICY_SCHEDULE": [
        "Summary",
        "Insured",
        "Cover Details",
        "Premium",
        "Period of Insurance",
        "Nominee",
        "Key Terms",
    ],
    "PRODUCT_TERMS": ["Overview", "Eligibility", "Cover Limits", "Premium Basis", "How to Buy"],
    "CLAIM_DECISION": ["Summary", "Decision", "Amount", "Next Steps"],
}

# Uploaded by admins (policy wordings, brochures): free-form sections, always PUBLIC (BR-RAG6).
FREEFORM_TYPES = {"POLICY_WORDING"}

ALL_TYPES = [*REQUIRED_SECTIONS, *sorted(FREEFORM_TYPES)]

TEMPLATES = {doc_type: f"{doc_type.lower()}.md.j2" for doc_type in REQUIRED_SECTIONS}

EVENT_TO_DOCTYPE = {
    "quote.created": "QUOTE",
    "policy.approved": "APPROVAL_NOTICE",
    "policy.rejected": "REJECTION_NOTICE",
    "payment.succeeded": "PAYMENT_RECEIPT",
    "policy.activated": "POLICY_SCHEDULE",
    "claim.approved": "CLAIM_DECISION",
    "claim.rejected": "CLAIM_DECISION",
}

# Fallback names (glossary); the live catalog from premium-service wins when available.
PRODUCT_NAMES = {
    "TERM_LIFE": "Term Life Protect",
    "HEALTH": "Health Shield (Individual)",
    "MOTOR": "Motor Secure (Private Car, Comprehensive)",
}

METADATA_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "doc_id",
        "doc_type",
        "schema_version",
        "tenant_id",
        "title",
        "language",
        "visibility",
        "customer_user_id",
        "product_code",
        "policy_number",
        "quote_id",
        "version",
        "generated_at",
        "source_event_id",
        "source_event_type",
    ],
    "properties": {
        "doc_id": {"type": "string", "minLength": 8},
        "doc_type": {"enum": ALL_TYPES},
        "schema_version": {"const": SCHEMA_VERSION},
        "tenant_id": {"type": "string", "minLength": 1},
        "title": {"type": "string", "minLength": 3, "maxLength": 200},
        "language": {"const": "en-IN"},
        "visibility": {"enum": ["PRIVATE", "PUBLIC"]},
        "customer_user_id": {"type": ["string", "null"]},
        "product_code": {"enum": ["TERM_LIFE", "HEALTH", "MOTOR"]},
        "policy_number": {"type": ["string", "null"], "pattern": "^POL-[0-9]{4}-[0-9A-F]{8}$"},
        "quote_id": {"type": ["string", "null"]},
        "version": {"type": "integer", "minimum": 1},
        "generated_at": {"type": "string", "minLength": 10},
        "source_event_id": {"type": ["string", "null"]},
        "source_event_type": {"type": ["string", "null"]},
        "source_file": {"type": ["string", "null"]},
    },
}
