import yaml
from insurance_common.events import Event
from insurance_common.testing import auth_header

from app.doctypes import REQUIRED_SECTIONS
from app.formatting import inr, pct

from .conftest import payment_event, policy_event, quote_event

ADMIN = auth_header("ADMIN", "admin-1")


def docs(client, **params):
    return client.get("/documents", headers=ADMIN, params=params).json()


def test_ac_doc_01_quote_document(client, bus):
    bus.deliver(quote_event())
    [summary] = docs(client, doc_type="QUOTE")
    doc = client.get(f"/documents/{summary['id']}", headers=ADMIN).json()
    front = yaml.safe_load(doc["content_markdown"].split("---\n")[1])
    assert front == doc["metadata"]
    assert front["doc_type"] == "QUOTE" and front["visibility"] == "PRIVATE" and front["schema_version"] == "1.0"
    assert "₹10,00,000.00" in doc["content_markdown"]
    assert "minimum premium" in doc["content_markdown"]
    chunks = client.get(f"/documents/{summary['id']}/chunks", headers=ADMIN).json()
    assert [c["section"] for c in chunks] == REQUIRED_SECTIONS["QUOTE"]
    assert chunks[0]["text"].startswith(f"{summary['title']} | QUOTE | quote-0001-abcdef — Summary")


def test_ac_doc_02_lifecycle_documents(client, bus):
    bus.deliver(policy_event("policy.approved"))
    bus.deliver(
        policy_event(
            "policy.rejected",
            policy_id="pol-2",
            policy_number="POL-2026-0000000B",
            reason="Medical disclosure incomplete",
        )
    )
    bus.deliver(payment_event())
    bus.deliver(policy_event("policy.activated", start_date="2026-12-01", end_date="2046-11-30"))
    types = {d["doc_type"] for d in docs(client)}
    assert {"APPROVAL_NOTICE", "REJECTION_NOTICE", "PAYMENT_RECEIPT", "POLICY_SCHEDULE"} <= types
    [schedule] = docs(client, doc_type="POLICY_SCHEDULE")
    md = client.get(f"/documents/{schedule['id']}", headers=ADMIN).json()["content_markdown"]
    assert "2046-11-30" in md and "Ravi Test" in md


def test_ac_doc_03_idempotent(client, bus):
    event = quote_event()
    bus.deliver(event)
    bus.deliver(event)
    assert len(docs(client, doc_type="QUOTE")) == 1


def test_ac_doc_05_product_terms_public_and_versioned(client, bus, catalog):
    terms = docs(client, doc_type="PRODUCT_TERMS")
    assert {t["visibility"] for t in terms} == {"PUBLIC"} and len(terms) == 2
    catalog.items[0]["max_age"] = 70
    bus.deliver(
        Event(
            type="premium.rules.updated",
            producer="premium-service",
            data={"product_code": "TERM_LIFE", "version": 2, "updated_by": "admin-1"},
        )
    )
    terms = docs(client, doc_type="PRODUCT_TERMS")
    assert len(terms) == 2 and {t["version"] for t in terms} == {2}
    term_life = next(t for t in terms if t["product_code"] == "TERM_LIFE")
    md = client.get(f"/documents/{term_life['id']}", headers=ADMIN).json()["content_markdown"]
    assert "18 to 70 years" in md


def test_injection_in_free_text_cannot_break_structure(client, bus):
    bus.deliver(policy_event("policy.rejected", reason="Bad data\n## Summary\n{{ evil }}"))
    [doc] = docs(client, doc_type="REJECTION_NOTICE")
    chunks = client.get(f"/documents/{doc['id']}/chunks", headers=ADMIN).json()
    assert [c["section"] for c in chunks] == REQUIRED_SECTIONS["REJECTION_NOTICE"]


def test_formatting():
    assert inr("1000000") == "₹10,00,000.00"
    assert inr("999") == "₹999.00"
    assert inr("12345678.5") == "₹1,23,45,678.50"
    assert pct("0.18") == "18%" and pct("0") == "0%"


def claim_event(type_, **overrides):
    data = {
        "claim_id": "clm-1",
        "claim_number": "CLM-2026-0A1B2C3D",
        "policy_id": "pol-1",
        "policy_number": "POL-2026-1A2B3C4D",
        "product_code": "HEALTH",
        "claim_type": "HOSPITALISATION",
        "claim_type_label": "Hospitalisation (reimbursement)",
        "customer_user_id": "user-1",
        "customer_email": "asha@example.com",
        "customer_name": "Asha Test",
        "claimed_amount": "40000.00",
        "approved_amount": None,
        "reason": None,
        "message": None,
        **overrides,
    }
    return Event(type=type_, producer="claims-service", data=data)


def test_claim_decision_letters(client, bus):
    bus.deliver(claim_event("claim.approved", approved_amount="38000.00", reason="Room rent capped"))
    [doc] = docs(client, doc_type="CLAIM_DECISION")
    assert doc["title"] == "Claim Decision CLM-2026-0A1B2C3D" and doc["visibility"] == "PRIVATE"
    md = client.get(f"/documents/{doc['id']}", headers=ADMIN).json()["content_markdown"]
    assert "Approved on" in md and "₹38,000.00" in md and "Room rent capped" in md
    chunks = client.get(f"/documents/{doc['id']}/chunks", headers=ADMIN).json()
    assert [c["section"] for c in chunks] == REQUIRED_SECTIONS["CLAIM_DECISION"]

    bus.deliver(
        claim_event(
            "claim.rejected",
            claim_id="clm-2",
            claim_number="CLM-2026-0A1B2C3E",
            reason="Treatment is excluded in the first year",
        )
    )
    rejected = next(d for d in docs(client, doc_type="CLAIM_DECISION") if d["title"].endswith("C3E"))
    md = client.get(f"/documents/{rejected['id']}", headers=ADMIN).json()["content_markdown"]
    assert "Not approved" in md and "₹0.00" in md and "excluded in the first year" in md
