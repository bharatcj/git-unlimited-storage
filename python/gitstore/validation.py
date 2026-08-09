from dataclasses import dataclass

from .errors import PayloadTooLarge, ValidationError

IMAGE = "image"
DOCUMENT = "document"
AUDIO = "audio"
VIDEO = "video"
ARCHIVE = "archive"
BINARY = "binary"

BLOCKED_CONTENT_TYPES = {
    "application/javascript",
    "application/php",
    "application/svg+xml",
    "application/x-httpd-php",
    "application/x-msdownload",
    "application/x-sh",
    "application/xhtml+xml",
    "application/xml",
    "image/svg+xml",
    "text/html",
    "text/javascript",
    "text/php",
    "text/xml",
}

ACTIVE_CONTENT_MARKERS = (
    b"<?php",
    b"<script",
    b"<svg",
    b"<!doctype html",
    b"<html",
    b"<%@",
)

EXTENSION_MEDIA_TYPES = {
    "avif": "image/avif",
    "bmp": "image/bmp",
    "gif": "image/gif",
    "heic": "image/heic",
    "jpg": "image/jpeg",
    "png": "image/png",
    "tif": "image/tiff",
    "webp": "image/webp",
    "pdf": "application/pdf",
    "mp3": "audio/mpeg",
    "ogg": "audio/ogg",
    "wav": "audio/wav",
    "mp4": "video/mp4",
    "webm": "video/webm",
    "zip": "application/zip",
    "bin": "application/octet-stream",
}

KIND_EXTENSIONS = {
    IMAGE: {"avif", "bmp", "gif", "heic", "jpg", "png", "tif", "webp"},
    DOCUMENT: {"pdf"},
    AUDIO: {"mp3", "ogg", "wav"},
    VIDEO: {"mp4", "webm"},
    ARCHIVE: {"zip"},
    BINARY: set(EXTENSION_MEDIA_TYPES),
}

MIN_MEANINGFUL_BYTES = 32


@dataclass(frozen=True)
class Detected:
    ext: str
    media_type: str
    kind: str


def _ftyp_brand(raw: bytes) -> str | None:
    if len(raw) < 12 or raw[4:8] != b"ftyp":
        return None
    return raw[8:12].decode("ascii", "ignore").lower()


def sniff(raw: bytes) -> Detected | None:
    if len(raw) < 4:
        return None
    if raw[:3] == b"\xff\xd8\xff":
        return Detected("jpg", "image/jpeg", IMAGE)
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return Detected("png", "image/png", IMAGE)
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return Detected("gif", "image/gif", IMAGE)
    if raw[:2] == b"BM":
        return Detected("bmp", "image/bmp", IMAGE)
    if raw[:4] in (b"II*\x00", b"MM\x00*"):
        return Detected("tif", "image/tiff", IMAGE)
    if raw[:4] == b"RIFF" and len(raw) >= 12:
        container = raw[8:12]
        if container == b"WEBP":
            return Detected("webp", "image/webp", IMAGE)
        if container == b"WAVE":
            return Detected("wav", "audio/wav", AUDIO)
    brand = _ftyp_brand(raw)
    if brand:
        if brand.startswith("avif") or brand.startswith("avis"):
            return Detected("avif", "image/avif", IMAGE)
        if brand.startswith("heic") or brand.startswith("heix") or brand.startswith("mif1"):
            return Detected("heic", "image/heic", IMAGE)
        return Detected("mp4", "video/mp4", VIDEO)
    if raw[:5] == b"%PDF-":
        return Detected("pdf", "application/pdf", DOCUMENT)
    if raw[:3] == b"ID3" or (raw[0] == 0xFF and raw[1] & 0xE0 == 0xE0):
        return Detected("mp3", "audio/mpeg", AUDIO)
    if raw[:4] == b"OggS":
        return Detected("ogg", "audio/ogg", AUDIO)
    if raw[:4] == b"\x1a\x45\xdf\xa3":
        return Detected("webm", "video/webm", VIDEO)
    if raw[:4] in (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"):
        return Detected("zip", "application/zip", ARCHIVE)
    return None


def carries_active_content(raw: bytes, window: int = 8192) -> bool:
    head = raw[:window].lower()
    return any(marker in head for marker in ACTIVE_CONTENT_MARKERS)


def normalize_content_type(declared: str | None) -> str:
    return (declared or "").split(";")[0].strip().lower()


def inspect(
    raw: bytes,
    *,
    declared_content_type: str | None = None,
    kind: str = IMAGE,
    max_bytes: int | None = None,
) -> Detected:
    if not raw:
        raise ValidationError("The uploaded file is empty")
    if max_bytes is not None and len(raw) > max_bytes:
        raise PayloadTooLarge(
            "The uploaded file is larger than the configured limit",
            detail=f"{len(raw)} bytes > {max_bytes} bytes",
        )
    if len(raw) < MIN_MEANINGFUL_BYTES:
        raise ValidationError("The uploaded file is too small to be a valid asset")

    declared = normalize_content_type(declared_content_type)
    if declared in BLOCKED_CONTENT_TYPES:
        raise ValidationError("This content type is not accepted")

    detected = sniff(raw)
    if detected is None:
        if kind == BINARY:
            return Detected("bin", "application/octet-stream", BINARY)
        raise ValidationError("The file signature did not match any accepted format")

    allowed = KIND_EXTENSIONS.get(kind)
    if allowed is None:
        raise ValidationError(f"Unknown validation kind {kind!r}")
    if detected.ext not in allowed:
        raise ValidationError(
            f"A {kind} was expected but the file is {detected.media_type}"
        )

    if declared and declared != "application/octet-stream" and declared != detected.media_type:
        raise ValidationError("The file contents do not match the declared content type")

    if detected.kind in (IMAGE, DOCUMENT) and carries_active_content(raw):
        raise ValidationError("The file embeds markup or script content and was rejected")

    return detected


def inspect_auto(
    raw: bytes,
    *,
    declared_content_type: str | None = None,
    kinds: tuple[str, ...] = (IMAGE, DOCUMENT),
    max_bytes: int | None = None,
) -> Detected:
    last: Exception | None = None
    for kind in kinds:
        try:
            return inspect(
                raw,
                declared_content_type=declared_content_type,
                kind=kind,
                max_bytes=max_bytes,
            )
        except ValidationError as exc:
            last = exc
    raise last if last else ValidationError("No accepted format matched")
