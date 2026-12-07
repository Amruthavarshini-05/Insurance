from insurance_common.testing import auth_header

from app.retrieval import BM25Retriever

from .conftest import policy_event, quote_event

USER1 = auth_header("CUSTOMER", "user-1")
USER2 = auth_header("CUSTOMER", "user-2")


def search(client, headers, query, **kw):
    r = client.post("/rag/search", headers=headers, json={"query": query, **kw})
    assert r.status_code == 200, r.text
    return r.json()["results"]


def test_ac_doc_06_document_access(client, bus):
    bus.deliver(quote_event("user-1", "quote-user1-0001"))
    own = client.get("/documents", headers=USER1).json()
    assert {d["doc_type"] for d in own} == {"QUOTE", "PRODUCT_TERMS"}
    other = client.get("/documents", headers=USER2).json()
    assert {d["doc_type"] for d in other} == {"PRODUCT_TERMS"}
    quote_doc = next(d for d in own if d["doc_type"] == "QUOTE")
    assert client.get(f"/documents/{quote_doc['id']}", headers=USER2).status_code == 404
    assert client.get(f"/documents/{quote_doc['id']}/chunks", headers=USER2).status_code == 404


def test_ac_doc_07_search_is_scoped_to_owner(client, bus):
    bus.deliver(quote_event("user-1", "quote-user1-0001"))
    bus.deliver(policy_event("policy.approved"))
    results = search(client, USER2, "premium breakdown quote validity approved payment due")
    assert all(r["metadata"]["visibility"] == "PUBLIC" for r in results)
    results = search(client, USER1, "when is my premium payment due")
    assert results and results[0]["section"] == "Payment Due"
    assert results == sorted(results, key=lambda r: r["score"], reverse=True)
    assert results[0]["metadata"]["policy_number"] == "POL-2026-1A2B3C4D"


def test_ac_doc_08_filters_and_top_k(client, bus):
    bus.deliver(quote_event())
    bus.deliver(policy_event("policy.approved"))
    results = search(client, USER1, "premium", filters={"doc_type": "QUOTE"}, top_k=2)
    assert len(results) <= 2 and {r["doc_type"] for r in results} == {"QUOTE"}
    results = search(client, USER1, "eligibility age", filters={"product_code": "HEALTH"})
    assert results and {r["metadata"]["product_code"] for r in results} == {"HEALTH"}


def test_search_validation(client):
    assert client.post("/rag/search", headers=USER1, json={"query": "x"}).status_code == 422
    assert client.post("/rag/search", json={"query": "premium"}).status_code == 401


def test_ac_doc_09_export_staff_only(client):
    assert client.get("/rag/chunks", headers=USER1).status_code == 403
    r = client.get("/rag/chunks", headers=auth_header("SERVICE", "service:indexer"))
    assert r.status_code == 200 and len(r.json()) == 10  # 2 products x 5 sections


def test_bm25_ranks_relevant_first():
    docs = [("a", "premium payment due now"), ("b", "nominee details"), ("c", "premium basis")]
    ranked = BM25Retriever().rank("payment due", docs, 3)
    assert ranked[0][0] == "a" and all(doc_id != "b" for doc_id, _ in ranked)
