import io

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.reading import FileRejected, check_file, ocr_available, read_document

TEXT = "FINAL HOSPITAL BILL\nPatient Name: Asha Test\nTotal Amount: 45000"
needs_ocr = pytest.mark.skipif(not ocr_available(), reason="tesseract not installed")


def scanned_image() -> Image.Image:
    img = Image.new("RGB", (1400, 400), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 42)
    except OSError:
        font = ImageFont.load_default(size=42)
    draw.multiline_text((40, 40), TEXT, fill="black", font=font, spacing=24)
    return img


def as_bytes(img: Image.Image, fmt: str) -> bytes:
    buf = io.BytesIO()
    img.save(buf, fmt)
    return buf.getvalue()


def text_pdf() -> bytes:
    """A one-page PDF with a real text layer, written by hand (no PDF library needed)."""
    lines = "".join(f"BT /F1 14 Tf 72 {760 - i * 20} Td ({line}) Tj ET\n" for i, line in enumerate(TEXT.splitlines()))
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(lines)} >>\nstream\n{lines}endstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = "%PDF-1.4\n", []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010d} 00000 n \n" for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return out.encode("latin-1")


def test_txt():
    assert read_document("bill.txt", TEXT.encode()) == (TEXT, "text")


def test_pdf_text_layer():
    text, method = read_document("bill.pdf", text_pdf(), ocr=False)
    assert method == "pdf-text" and "Asha Test" in text


@needs_ocr
def test_photo_is_read_with_ocr():
    text, method = read_document("bill.png", as_bytes(scanned_image(), "PNG"))
    assert method == "ocr" and "Asha" in text and "45000" in text


@needs_ocr
def test_scanned_pdf_is_read_with_ocr():
    text, method = read_document("bill.pdf", as_bytes(scanned_image(), "PDF"))
    assert method == "ocr" and "Asha" in text


def test_without_ocr_images_are_unreadable():
    assert read_document("bill.jpg", as_bytes(scanned_image(), "JPEG"), ocr=False) == ("", "none")


def test_file_checks():
    with pytest.raises(FileRejected):
        check_file("bill.docx", b"PK..")
    with pytest.raises(FileRejected):
        check_file("bill.png", b"%PDF-1.7")  # content doesn't match the extension
    with pytest.raises(FileRejected):
        check_file("bill.pdf", b"")
    assert check_file("BILL.PDF", b"%PDF-1.7") == ".pdf"
