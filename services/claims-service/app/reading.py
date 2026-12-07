"""Read text out of an uploaded claim document (input guardian + text extraction).

gpt-oss-20b only reads text, so photos and scanned PDFs go through OCR (tesseract; poppler's pdftoppm turns PDF
pages into images). If OCR tools are missing or nothing is readable, the document is marked UNVERIFIED for a
human instead of being rejected."""

from __future__ import annotations

import io
import re
import shutil
import subprocess  # nosec B404
import tempfile
from pathlib import Path

MAX_BYTES = 10 * 1024 * 1024
MAX_OCR_PAGES = 5
MIN_TEXT_CHARS = 30
ALLOWED = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".txt": "text/plain",
}
MAGIC = {".pdf": b"%PDF", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".png": b"\x89PNG"}
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class FileRejected(ValueError):
    pass


def check_file(filename: str, data: bytes) -> str:
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext not in ALLOWED:
        raise FileRejected("Upload a PDF, JPG, PNG or TXT file")
    if not data:
        raise FileRejected("The file is empty")
    if len(data) > MAX_BYTES:
        raise FileRejected("The file is larger than 10 MB")
    if ext in MAGIC and not data.startswith(MAGIC[ext]):
        raise FileRejected(f"The file content does not match its {ext} extension")
    return ext


def clean(text: str) -> str:
    text = _CONTROL.sub(" ", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def ocr_available() -> bool:
    return bool(shutil.which("tesseract"))


def _run(args: list[str], timeout: int = 90) -> bytes:
    # Fixed executable names, no shell, arguments are temp paths we created.
    return subprocess.run(args, capture_output=True, timeout=timeout, check=False).stdout  # noqa: S603 # nosec B603


def ocr_image_file(path: Path) -> str:
    return _run(["tesseract", str(path), "stdout", "-l", "eng", "--psm", "6"]).decode("utf-8", "replace")


def ocr_pdf(data: bytes) -> str:
    if not shutil.which("pdftoppm"):
        return ""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.pdf"
        src.write_bytes(data)
        _run(["pdftoppm", "-r", "200", "-l", str(MAX_OCR_PAGES), "-png", str(src), str(Path(tmp) / "page")])
        pages = sorted(Path(tmp).glob("page*.png"))
        return "\n".join(ocr_image_file(p) for p in pages)


def read_document(filename: str, data: bytes, ocr: bool | None = None) -> tuple[str, str]:
    """Returns (text, method) with method in text / pdf-text / ocr / none."""
    ext = check_file(filename, data)
    use_ocr = ocr_available() if ocr is None else ocr
    if ext == ".txt":
        return clean(data.decode("utf-8", "replace")), "text"
    if ext == ".pdf":
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(data))
            text = clean("\n".join(page.extract_text() or "" for page in reader.pages[:20]))
        except Exception:  # noqa: BLE001 - damaged PDF: fall through to OCR / none
            text = ""
        if len(text) >= MIN_TEXT_CHARS:
            return text, "pdf-text"
        if use_ocr:
            text = clean(ocr_pdf(data))
            if len(text) >= MIN_TEXT_CHARS:
                return text, "ocr"
        return "", "none"
    if use_ocr:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / f"image{ext}"
            path.write_bytes(data)
            text = clean(ocr_image_file(path))
        if len(text) >= MIN_TEXT_CHARS:
            return text, "ocr"
    return "", "none"
