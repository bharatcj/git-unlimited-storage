import pytest

from gitstore import DOCUMENT, IMAGE, PayloadTooLarge, ValidationError, inspect, sniff
from tests.conftest import JPEG_STUB, PDF_STUB, PNG_1PX, SVG_STUB


def test_sniff_png():
    detected = sniff(PNG_1PX)
    assert detected.ext == "png"
    assert detected.media_type == "image/png"
    assert detected.kind == IMAGE


def test_sniff_jpeg():
    assert sniff(JPEG_STUB).ext == "jpg"


def test_sniff_pdf():
    detected = sniff(PDF_STUB)
    assert detected.ext == "pdf"
    assert detected.kind == DOCUMENT


def test_sniff_unknown_returns_none():
    assert sniff(b"not a real file at all, just text") is None


def test_inspect_accepts_matching_declaration():
    detected = inspect(PNG_1PX, declared_content_type="image/png", kind=IMAGE)
    assert detected.ext == "png"


def test_inspect_rejects_mismatched_declaration():
    with pytest.raises(ValidationError):
        inspect(PNG_1PX, declared_content_type="image/jpeg", kind=IMAGE)


def test_inspect_rejects_svg_payload():
    with pytest.raises(ValidationError):
        inspect(SVG_STUB, declared_content_type="image/svg+xml", kind=IMAGE)


def test_inspect_rejects_pdf_when_image_expected():
    with pytest.raises(ValidationError):
        inspect(PDF_STUB, kind=IMAGE)


def test_inspect_rejects_empty():
    with pytest.raises(ValidationError):
        inspect(b"", kind=IMAGE)


def test_inspect_enforces_size_limit():
    with pytest.raises(PayloadTooLarge):
        inspect(PNG_1PX, kind=IMAGE, max_bytes=10)


def test_polyglot_image_with_script_is_rejected():
    poisoned = JPEG_STUB + b"<script>alert(1)</script>" + b"\x00" * 32
    with pytest.raises(ValidationError):
        inspect(poisoned, kind=IMAGE)
