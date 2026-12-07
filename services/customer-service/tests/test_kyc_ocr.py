"""Photographed / scanned ID documents go through OCR; without AI settings KYC still runs its rule checks."""

import io

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.reading import FileRejected, check_file, ocr_available, read_document

from .conftest import VALID
from .test_kyc import CUST, profile, up

needs_ocr = pytest.mark.skipif(not ocr_available(), reason="tesseract not installed")

PAN_CARD = "INCOME TAX DEPARTMENT\nPermanent Account Number Card\nABCPT1234F\nName: Asha Test\nDOB: 17/05/1990"


def photo(text: str) -> Image.Image:
    img = Image.new("RGB", (1500, 520), "white")
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 44)
    except OSError:
        font = ImageFont.load_default(size=44)
    ImageDraw.Draw(img).multiline_text((50, 40), text, fill="black", font=font, spacing=26)
    return img


def as_bytes(img: Image.Image, fmt: str) -> bytes:
    buf = io.BytesIO()
    img.save(buf, fmt)
    return buf.getvalue()


@needs_ocr
def test_photographed_pan_card_is_read_and_verified(client):
    profile(client)
    doc = up(client, "PAN", "", filename="pan.png", data=as_bytes(photo(PAN_CARD), "PNG")).json()
    assert doc["masked_number"] == "XXXXXX234F", doc
    assert doc["status"] == "VERIFIED", doc


@needs_ocr
def test_scanned_pdf_is_read_with_ocr():
    text, method = read_document(
        "aadhaar.pdf", as_bytes(photo("Unique Identification Authority\n4987 1234 5679"), "PDF")
    )
    assert method == "ocr" and "4987" in text


def test_without_ocr_a_photo_goes_to_a_person(client, monkeypatch):
    from app import reading

    monkeypatch.setattr(reading, "ocr_available", lambda: False)
    profile(client)
    doc = up(client, "PAN", "", filename="pan.jpg", data=as_bytes(photo(PAN_CARD), "JPEG")).json()
    assert doc["status"] == "NEEDS_REVIEW" and "couldn't read" in doc["message"]


def test_kyc_without_ai_settings_still_checks_rules(bus, blobs, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import create_app

    monkeypatch.delenv("AZURE_AI_ENDPOINT", raising=False)
    with TestClient(create_app("sqlite://", bus, blobs)) as c:
        c.post("/customers/me", json=VALID, headers=CUST)
        doc = up(c, "PAN", PAN_CARD).json()
        assert doc["status"] == "NEEDS_REVIEW"  # rules passed, AI unavailable → a person confirms
        assert {ch["name"] for ch in doc["checks"] if ch["result"] == "PASS"} >= {"Issuer", "ID number", "Name"}


def test_file_type_checks():
    with pytest.raises(FileRejected):
        check_file("id.gif", b"GIF89a")
    with pytest.raises(FileRejected):
        check_file("id.jpg", b"%PDF-1.7")
    assert check_file("ID.TXT", b"hello") == ".txt"
