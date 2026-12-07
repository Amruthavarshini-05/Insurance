#!/usr/bin/env python3
"""RAG retrieval quality gate (harness: verification).

Builds a known corpus in an in-process document-service (product terms, two customers' lifecycle documents,
one uploaded policy wording), then runs harness/rag_eval/questions.yaml through /rag/search and reports:
  - hit rate @k: the expected doc_type + section is in the top k (target >= --min-hit-rate)
  - refusal accuracy: off-topic questions retrieve nothing relevant
  - access leaks: a customer never receives another customer's chunk (must be 0)
Exit code 1 when a gate fails. Usage: python harness/rag_eval/run_eval.py [--embeddings hash|local] [--min-hit-rate 0.9]"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVICE = ROOT / "services" / "document-service"
sys.path[:0] = [str(SERVICE), str(SERVICE / "tests")]
os.environ.setdefault("JWT_SECRET", "test-only-secret-not-for-production-0123456789")
os.environ.pop("REDIS_URL", None)

import yaml  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from insurance_common.events import Event, InMemoryBus  # noqa: E402
from insurance_common.testing import auth_header  # noqa: E402

from app.embeddings import HashEmbedder, build_embedder  # noqa: E402
from app.main import create_app  # noqa: E402
from app.storage import MemoryBlobStore  # noqa: E402

MIN_VECTOR_SCORE = {"hash": 0.35, "local": 0.55}
PRODUCTS = [
    {"product_code": "TERM_LIFE", "name": "Term Life Protect", "min_sum_insured": "500000.00",
     "max_sum_insured": "20000000.00", "min_term_years": 5, "max_term_years": 40, "min_age": 18, "max_age": 65},
    {"product_code": "HEALTH", "name": "Health Shield (Individual)", "min_sum_insured": "300000.00",
     "max_sum_insured": "10000000.00", "min_term_years": 1, "max_term_years": 3, "min_age": 18, "max_age": 75},
    {"product_code": "MOTOR", "name": "Motor Secure (Private Car, Comprehensive)", "min_sum_insured": "50000.00",
     "max_sum_insured": "5000000.00", "min_term_years": 1, "max_term_years": 3, "min_age": 18, "max_age": 75},
]
WORDING = b"""# Health Shield policy wording
## Waiting periods
Pre-existing diseases are covered after a waiting period of 36 months from the first policy start date.
## Maternity
Maternity and newborn expenses are not covered under the individual Health Shield plan.
## Claims
Cashless claims must be intimated to the insurer at least 48 hours before a planned hospitalisation.
"""


class Catalog:
    def products(self):
        return PRODUCTS


def policy(user, number, **extra):
    return {"policy_id": f"pol-{user}", "policy_number": number, "quote_id": f"q-{user}", "customer_user_id": user,
            "customer_email": f"{user}@example.com", "customer_name": user.title(), "product_code": "HEALTH",
            "sum_insured": "500000.00", "term_years": 1, "annual_premium": "11812.50", "nominee_name": "Ravi Test",
            "decided_by": "uw-1", "reason": None, "start_date": None, "end_date": None, "activated_at": None, **extra}


def build_corpus(client, bus):
    bus.deliver(Event(type="quote.created", producer="eval", data={
        "quote_id": "q-user-1-abcdef", "customer_user_id": "user-1", "customer_email": "u1@example.com",
        "customer_name": "Asha", "product_code": "HEALTH", "sum_insured": "500000.00", "term_years": 1,
        "age_at_quote": 36, "total_premium": "11812.50", "rule_version": 1, "valid_until": "2026-12-31T00:00:00+00:00",
        "breakdown": {"base_premium": "9000.00", "age_factor": "1.25", "risk_multiplier": "1.05",
                      "loaded_premium": "11812.50", "min_premium_applied": False, "net_premium": "11812.50",
                      "gst_rate": "0", "gst": "0.00", "total_premium": "11812.50"}}))
    bus.deliver(Event(type="policy.approved", producer="eval", data=policy("user-1", "POL-2026-AAAA1111")))
    bus.deliver(Event(type="payment.succeeded", producer="eval", data={
        "payment_id": "pay-1", "policy_id": "pol-user-1", "policy_number": "POL-2026-AAAA1111",
        "customer_user_id": "user-1", "customer_email": "u1@example.com", "customer_name": "Asha",
        "product_code": "HEALTH", "amount": "11812.50", "currency": "INR", "method": "UPI", "provider_ref": "psp_42",
        "failure_reason": None, "paid_at": "2026-12-01T10:00:00+00:00"}))
    bus.deliver(Event(type="policy.activated", producer="eval", data=policy(
        "user-1", "POL-2026-AAAA1111", start_date="2026-12-01", end_date="2027-11-30")))
    bus.deliver(Event(type="policy.rejected", producer="eval", data=policy(
        "user-2", "POL-2026-BBBB2222", reason="Medical disclosure for diabetes was incomplete")))
    r = client.post("/documents/upload", headers=auth_header("ADMIN", "admin-1"),
                    files={"file": ("health.md", WORDING, "text/markdown")},
                    data={"product_code": "HEALTH", "title": "Health Shield policy wording"})
    assert r.status_code == 201, r.text


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--embeddings", default=os.getenv("EVAL_EMBEDDINGS", "hash"), choices=["hash", "local"])
    parser.add_argument("--min-hit-rate", type=float, default=0.9)
    args = parser.parse_args()
    spec = yaml.safe_load((Path(__file__).parent / "questions.yaml").read_text())
    embedder = HashEmbedder() if args.embeddings == "hash" else (os.environ.update(EMBEDDINGS="local") or build_embedder())
    min_vec = MIN_VECTOR_SCORE[args.embeddings]
    bus = InMemoryBus("eval")
    app = create_app("sqlite://", bus, Catalog(), sync_startup=True, blob=MemoryBlobStore("eval"), embedder=embedder)
    hits = total = refusals_ok = refusals = leaks = 0
    with TestClient(app) as client:
        build_corpus(client, bus)
        for q in spec["questions"]:
            filters = {"product_code": q["product_code"]} if q.get("product_code") else {}
            r = client.post("/rag/search", headers=auth_header("CUSTOMER", q["user"]),
                            json={"query": q["question"], "top_k": spec["top_k"], "filters": filters})
            results = r.json()["results"]
            leaks += sum(1 for x in results if x["metadata"]["customer_user_id"] not in (None, q["user"]))
            relevant = [x for x in results if x["keyword_score"] > 0 or (x["vector_score"] or 0) >= min_vec]
            if q.get("expect") == "none":
                refusals += 1
                ok = not relevant
                refusals_ok += ok
            else:
                total += 1
                ok = any(x["doc_type"] == q["doc_type"] and x["section"].startswith(q["section"]) for x in relevant)
                hits += ok
            top = f"{results[0]['doc_type']} / {results[0]['section']}" if results else "-"
            print(f"{'PASS' if ok else 'FAIL'}  {q['id']}  {q['question'][:58]:58}  top: {top}")
    hit_rate = hits / total if total else 0.0
    print(f"\nembeddings={embedder.name}  hit rate @{spec['top_k']}: {hits}/{total} = {hit_rate:.0%}  "
          f"refusals: {refusals_ok}/{refusals}  access leaks: {leaks}")
    failed = hit_rate < args.min_hit_rate or refusals_ok < refusals or leaks > 0
    print("RAG EVAL " + ("FAILED" if failed else "PASSED"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
