import re

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from insurance_common.auth import ADMIN, SERVICE, UNDERWRITER, Principal, get_principal, require_roles
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from .generator import Deps, store_document
from .guard import DocumentValidationError
from .ingest import ALLOWED, UploadRejected, check_upload, sections_from_upload
from .models import Chunk, Document
from .retrieval import hybrid
from .schemas import ChunkOut, DocType, DocumentOut, DocumentSummary, ProductCode, SearchRequest, SearchResponse

STAFF = {ADMIN, UNDERWRITER, SERVICE}
MAX_CANDIDATES = 5000


def summary(d: Document) -> dict:
    return {
        "id": d.id,
        "doc_type": d.doc_type,
        "title": d.title,
        "visibility": d.visibility,
        "product_code": d.product_code,
        "policy_number": d.policy_number,
        "version": d.version,
        "source_file": d.source_file,
        "size_bytes": d.size_bytes,
        "created_at": d.created_at,
    }


def chunk_out(c: Chunk) -> dict:
    return {
        "chunk_id": c.id,
        "document_id": c.document_id,
        "seq": c.seq,
        "doc_type": c.doc_type,
        "title": c.document.title,
        "section": c.section,
        "text": c.text,
        "metadata": c.document.doc_metadata,
    }


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "document"


def build_router(database, deps: Deps) -> APIRouter:
    router = APIRouter(tags=["documents"])
    get_db = database.dependency

    def access_filter(model, p: Principal):
        """BR-D3: customers see their own documents plus PUBLIC ones."""
        if p.role in STAFF:
            return None
        return or_(model.customer_user_id == p.sub, model.visibility == "PUBLIC")

    def load_document(db: Session, document_id: str, p: Principal) -> Document:
        doc = db.get(Document, document_id)
        if doc is None or (p.role not in STAFF and doc.visibility != "PUBLIC" and doc.customer_user_id != p.sub):
            raise HTTPException(404, "Document not found")
        return doc

    def read_blob(name: str) -> bytes:
        try:
            return deps.blob.get(name)
        except FileNotFoundError as exc:
            raise HTTPException(404, "Document file not found in storage") from exc

    @router.get("/documents", response_model=list[DocumentSummary])
    def list_documents(
        doc_type: DocType | None = None,
        policy_number: str | None = Query(default=None, max_length=20),
        limit: int = Query(50, ge=1, le=200),
        p: Principal = Depends(get_principal),
        db: Session = Depends(get_db),
    ):
        stmt = select(Document).order_by(Document.created_at.desc()).limit(limit)
        cond = access_filter(Document, p)
        if cond is not None:
            stmt = stmt.where(cond)
        if doc_type:
            stmt = stmt.where(Document.doc_type == doc_type)
        if policy_number:
            stmt = stmt.where(Document.policy_number == policy_number)
        return [summary(d) for d in db.scalars(stmt).all()]

    @router.post("/documents/upload", status_code=201, response_model=DocumentSummary)
    async def upload(
        request: Request,
        file: UploadFile = File(...),
        product_code: ProductCode = Form(...),
        title: str = Form(..., min_length=3, max_length=150),
        p: Principal = Depends(require_roles(ADMIN)),
        db: Session = Depends(get_db),
    ):
        data = await file.read()
        filename = re.sub(r"[^A-Za-z0-9._-]+", "_", file.filename or "upload")[-120:]
        try:
            ext = check_upload(filename, data)
            sections = sections_from_upload(ext, data)
            doc = store_document(
                db,
                deps,
                "POLICY_WORDING",
                subject_id=f"{product_code}:{slug(title)}",
                title=title,
                customer_user_id=None,
                product_code=product_code,
                policy_number=None,
                quote_id=None,
                sections=sections,
                source={"filename": filename, "data": data, "content_type": ALLOWED[ext]},
                uploaded_by=p.sub,
            )
        except (UploadRejected, DocumentValidationError) as exc:
            raise HTTPException(422, str(exc)) from exc
        return summary(doc)

    @router.get("/documents/{document_id}", response_model=DocumentOut)
    def get_document(document_id: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        d = load_document(db, document_id, p)
        content = read_blob(d.blob_name).decode("utf-8")
        return {
            **summary(d),
            "metadata": d.doc_metadata,
            "content_markdown": content,
            "storage": {
                "container": deps.blob.container_name,
                "blob_name": d.blob_name,
                "source_blob_name": d.source_blob_name,
            },
        }

    @router.get("/documents/{document_id}/file")
    def download(document_id: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        d = load_document(db, document_id, p)
        if d.source_blob_name:
            data, media, name = read_blob(d.source_blob_name), d.source_content_type, d.source_file
        else:
            data, media, name = read_blob(d.blob_name), "text/markdown; charset=utf-8", f"{slug(d.title)}.md"
        return Response(
            content=data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'}
        )

    @router.get("/documents/{document_id}/chunks", response_model=list[ChunkOut])
    def get_chunks(document_id: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        d = load_document(db, document_id, p)
        return [chunk_out(c) for c in d.chunks]

    @router.post("/rag/search", response_model=SearchResponse)
    def search(body: SearchRequest, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        stmt = select(Chunk).options(selectinload(Chunk.document)).limit(MAX_CANDIDATES)
        cond = access_filter(Chunk, p)  # filter BEFORE ranking
        if cond is not None:
            stmt = stmt.where(cond)
        f = body.filters
        if f.doc_type:
            stmt = stmt.where(Chunk.doc_type == f.doc_type)
        if f.policy_number:
            stmt = stmt.where(Chunk.policy_number == f.policy_number)
        if f.product_code:
            stmt = stmt.where(Chunk.product_code == f.product_code)
        candidates = {c.id: c for c in db.scalars(stmt).all()}
        hits = hybrid(body.query, body.mode, candidates, deps.embedder, body.top_k)
        return {
            "query": body.query,
            "mode": body.mode,
            "embedding_model": deps.embedder.name,
            "results": [
                {
                    **chunk_out(candidates[h.chunk_id]),
                    "score": h.score,
                    "keyword_score": h.keyword_score,
                    "vector_score": h.vector_score,
                }
                for h in hits
            ],
        }

    @router.get("/rag/chunks", response_model=list[ChunkOut])
    def export_chunks(
        limit: int = Query(500, ge=1, le=1000),
        offset: int = Query(0, ge=0),
        _p: Principal = Depends(require_roles(ADMIN, SERVICE)),
        db: Session = Depends(get_db),
    ):
        stmt = (
            select(Chunk)
            .options(selectinload(Chunk.document))
            .order_by(Chunk.document_id, Chunk.seq)
            .limit(limit)
            .offset(offset)
        )
        return [chunk_out(c) for c in db.scalars(stmt).all()]

    return router
