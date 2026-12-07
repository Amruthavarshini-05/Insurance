"""RAG v2: Azure Blob storage, uploads, embeddings, hybrid retrieval (AC-DOC-10 .. AC-DOC-17)."""

import os

import pytest
from insurance_common.testing import auth_header

from app.embeddings import HashEmbedder, dot
from app.generator import reindex_stale
from app.models import Chunk

from .conftest import policy_event, quote_event
from .pdf_fixture import make_pdf

ADMIN = auth_header("ADMIN", "admin-1")
USER1 = auth_header("CUSTOMER", "user-1")
USER2 = auth_header("CUSTOMER", "user-2")

WORDING_MD = b"""# Health Shield policy wording

## Waiting periods
Pre-existing diseases are covered after a waiting period of 36 months from the first policy start date.

## Maternity
Maternity expenses are not covered under the individual Health Shield plan.

## Claims
Cashless claims must be intimated to the insurer at least 48 hours before a planned hospitalisation.
"""


def upload(
    client,
    name="wording.md",
    data=WORDING_MD,
    product="HEALTH",
    title="Health Shield wording",
    headers=ADMIN,
    ctype="text/markdown",
):
    return client.post(
        "/documents/upload",
        headers=headers,
        files={"file": (name, data, ctype)},
        data={"product_code": product, "title": title},
    )


def search(client, headers, query, **kw):
    r = client.post("/rag/search", headers=headers, json={"query": query, **kw})
    assert r.status_code == 200, r.text
    return r.json()["results"]


def test_ac_doc_10_generated_documents_live_in_blob_storage(client, bus, blob):
    bus.deliver(quote_event())
    [doc] = client.get("/documents", headers=ADMIN, params={"doc_type": "QUOTE"}).json()
    full = client.get(f"/documents/{doc['id']}", headers=ADMIN).json()
    name = full["storage"]["blob_name"]
    assert name.startswith("generated/quote/term_life/") and full["storage"]["container"] == "test-documents"
    assert blob.get(name).decode() == full["content_markdown"]
    assert blob.blobs[name][2]["visibility"] == "PRIVATE"


def test_ac_doc_11_upload_markdown_wording(client, blob, bus):
    r = upload(client)
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["doc_type"] == "POLICY_WORDING" and doc["visibility"] == "PUBLIC" and doc["source_file"] == "wording.md"
    chunks = client.get(f"/documents/{doc['id']}/chunks", headers=USER2).json()
    assert [c["section"] for c in chunks] == ["Waiting periods", "Maternity", "Claims"]
    original = client.get(f"/documents/{doc['id']}/file", headers=USER1)
    assert original.status_code == 200 and original.content == WORDING_MD
    assert any(e.type == "document.indexed" and e.data["chunks"] == 3 for e in bus.published)


def test_ac_doc_12_upload_pdf(client):
    pdf = make_pdf(
        [
            "Term Life Protect policy wording",
            "Suicide exclusion applies in the first 12 months.",
            "The free look period is 30 days from receipt of the policy.",
        ]
    )
    r = upload(client, "term.pdf", pdf, "TERM_LIFE", "Term Life wording", ctype="application/pdf")
    assert r.status_code == 201, r.text
    hits = search(client, USER1, "free look period days", filters={"doc_type": "POLICY_WORDING"})
    assert hits and hits[0]["section"] == "Page 1" and "30 days" in hits[0]["text"]


@pytest.mark.parametrize(
    "name,data,expected",
    [
        ("virus.exe", b"MZ...", "Only .pdf"),
        ("fake.pdf", b"not a pdf", "not a valid PDF"),
        ("empty.md", b"", "empty"),
        ("big.txt", b"x" * (10 * 1024 * 1024 + 1), "10 MB"),
        ("blank.md", b"#  \n\n   \n", "No readable text"),
    ],
)
def test_ac_doc_13_upload_guards(client, name, data, expected):
    r = upload(client, name, data)
    assert r.status_code == 422 and expected in r.json()["detail"]


def test_ac_doc_13_upload_is_admin_only(client):
    assert upload(client, headers=USER1).status_code == 403
    assert upload(client, headers=auth_header("UNDERWRITER")).status_code == 403


def test_ac_doc_14_new_version_replaces_old_and_its_blobs(client, blob):
    first = upload(client).json()
    second = upload(client, data=WORDING_MD.replace(b"36 months", b"24 months")).json()
    assert second["version"] == 2
    wordings = client.get("/documents", headers=ADMIN, params={"doc_type": "POLICY_WORDING"}).json()
    assert [w["id"] for w in wordings] == [second["id"]]
    assert not any(first["id"] in name for name in blob.blobs)
    hits = search(client, USER1, "waiting period pre-existing months")
    assert "24 months" in hits[0]["text"]


def test_ac_doc_15_hybrid_modes_and_scores(client, bus):
    upload(client)
    bus.deliver(policy_event("policy.approved"))
    for mode in ("keyword", "vector", "hybrid"):
        hits = search(client, USER1, "is maternity covered", mode=mode)
        assert hits[0]["section"] == "Maternity", mode
    hit = search(client, USER1, "is maternity covered")[0]
    assert hit["keyword_score"] > 0 and hit["vector_score"] is not None
    r = client.post("/rag/search", headers=USER1, json={"query": "maternity", "mode": "magic"})
    assert r.status_code == 422


def test_ac_doc_16_vector_search_still_scoped_to_owner(client, bus):
    bus.deliver(policy_event("policy.approved"))
    hits = search(client, USER2, "approval notice payment due POL-2026-1A2B3C4D", mode="vector", top_k=20)
    assert all(h["metadata"]["visibility"] == "PUBLIC" for h in hits)


def test_ac_doc_17_reindex_after_embedding_model_change(client):
    upload(client)
    database = client.app.state.database
    other = HashEmbedder(dim=64)
    with database.session() as db:
        assert reindex_stale(db, other) > 0
        chunk = db.query(Chunk).first()
        assert chunk.embedding_model == "hash-64" and len(chunk.embedding) == 64
        assert reindex_stale(db, other) == 0


def test_hash_embedder_is_normalised_and_deterministic():
    e = HashEmbedder()
    a, b = e.embed(["maternity cover", "maternity cover"])
    assert a == b and abs(dot(a, a) - 1) < 1e-9


@pytest.mark.skipif(not os.getenv("AZURITE_CONNECTION_STRING"), reason="needs Azurite (Azure Blob emulator)")
def test_azure_blob_store_against_azurite():
    from app.storage import AzureBlobStore

    store = AzureBlobStore(os.environ["AZURITE_CONNECTION_STRING"], "pytest-documents")
    store.put("a/b.md", b"hello", "text/markdown", {"doc_id": "x"})
    assert store.get("a/b.md") == b"hello"
    store.delete("a/b.md")
    with pytest.raises(FileNotFoundError):
        store.get("a/b.md")
