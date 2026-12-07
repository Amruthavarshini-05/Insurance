"""Turn an uploaded file (PDF, Markdown or text) into a sectioned Markdown body. Input guardian for uploads."""

import io
import re

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED = {".pdf": "application/pdf", ".md": "text/markdown", ".txt": "text/plain"}
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TEMPLATE = re.compile(r"\{[{%]|[%}]\}")


class UploadRejected(ValueError):
    pass


def clean(text: str) -> str:
    text = _CONTROL.sub(" ", text)
    text = _TEMPLATE.sub(" ", text)  # keeps the output guard's "no template markers" rule satisfiable
    return re.sub(r"[ \t]+", " ", text).strip()


def check_upload(filename: str, data: bytes) -> str:
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext not in ALLOWED:
        raise UploadRejected("Only .pdf, .md and .txt files are accepted")
    if not data:
        raise UploadRejected("The file is empty")
    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadRejected("The file is larger than 10 MB")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise UploadRejected("The file is not a valid PDF")
    return ext


def sections_from_upload(ext: str, data: bytes) -> list[tuple[str, str]]:
    """Return [(section name, text)] with no empty sections."""
    if ext == ".pdf":
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(data))
            pages = [(f"Page {i}", clean(page.extract_text() or "")) for i, page in enumerate(reader.pages, 1)]
        except Exception as exc:  # noqa: BLE001 - any parser failure is a bad upload
            raise UploadRejected("The PDF could not be read") from exc
        sections = [(name, text) for name, text in pages if text]
    else:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UploadRejected("Text files must be UTF-8") from exc
        sections, current, buf = [], "Introduction", []
        for line in text.splitlines():
            m = re.match(r"^#{1,6}\s+(.+)$", line)
            if m:
                if clean(" ".join(buf)):
                    sections.append((current, "\n".join(clean(b) for b in buf if clean(b))))
                current, buf = clean(m.group(1))[:100] or "Section", []
            else:
                buf.append(line)
        if clean(" ".join(buf)):
            sections.append((current, "\n".join(clean(b) for b in buf if clean(b))))
    if not sections:
        raise UploadRejected("No readable text found (scanned PDFs need OCR first)")
    return sections
