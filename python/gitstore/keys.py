import hashlib
import posixpath
import re
import uuid
from datetime import datetime, timezone

from .errors import ValidationError

SAFE_SEGMENT = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
UNSAFE_CHARS = re.compile(r"[^a-zA-Z0-9._-]+")
RESERVED_SEGMENTS = {".git", ".github", "..", "."}


def slugify(value: str, fallback: str = "file") -> str:
    cleaned = UNSAFE_CHARS.sub("-", value.strip().lower()).strip("-._")
    cleaned = re.sub(r"-{2,}", "-", cleaned)
    return cleaned[:64] or fallback


def reject_traversal(raw: str) -> list[str]:
    segments = raw.replace("\\", "/").split("/")
    if any(segment in (".", "..") for segment in segments):
        raise ValidationError("Path traversal is not allowed")
    return [segment for segment in segments if segment]


def normalize_folder(folder: str) -> str:
    parts = reject_traversal(folder)
    if not parts:
        raise ValidationError("A folder name is required")
    normalized = []
    for part in parts:
        slug = slugify(part, fallback="")
        if not slug or slug in RESERVED_SEGMENTS or not SAFE_SEGMENT.match(slug):
            raise ValidationError(f"Folder segment {part!r} is not allowed")
        normalized.append(slug)
    return "/".join(normalized)


def date_shard(moment: datetime | None = None) -> str:
    now = moment or datetime.now(timezone.utc)
    return f"{now.year:04d}/{now.month:02d}"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def build_key(
    root: str,
    folder: str,
    ext: str,
    *,
    raw: bytes | None = None,
    filename: str | None = None,
    shard_by_date: bool = True,
    content_addressed: bool = False,
    moment: datetime | None = None,
) -> str:
    segments: list[str] = []
    root_clean = root.strip("/")
    if root_clean:
        segments.append(root_clean)
    segments.append(normalize_folder(folder))
    if shard_by_date:
        segments.append(date_shard(moment))

    if content_addressed:
        if raw is None:
            raise ValidationError("Content addressed keys require the file bytes")
        stem = digest(raw)[:40]
    elif filename:
        base = filename.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        stem = f"{slugify(base)}-{uuid.uuid4().hex[:12]}"
    else:
        stem = uuid.uuid4().hex

    segments.append(f"{stem}.{ext.lower().lstrip('.')}")
    return posixpath.join(*segments)


def parse_key(root: str, candidate: str, allowed_folders: set[str] | None = None) -> str:
    if not candidate:
        raise ValidationError("An object key is required")
    unquoted = candidate.split("?", 1)[0].split("#", 1)[0]
    parts = reject_traversal(unquoted)
    if not parts:
        raise ValidationError("An object key is required")

    root_clean = root.strip("/")
    if root_clean:
        root_parts = root_clean.split("/")
        while len(parts) >= len(root_parts) and parts[: len(root_parts)] == root_parts:
            parts = parts[len(root_parts) :]
        if not parts:
            raise ValidationError("An object key is required")

    for part in parts:
        if part in RESERVED_SEGMENTS or part.startswith("-"):
            raise ValidationError("That object key is not allowed")
        if not SAFE_SEGMENT.match(part.lower()):
            raise ValidationError("That object key is not allowed")

    if allowed_folders is not None and parts[0] not in allowed_folders:
        raise ValidationError("That folder is not served")

    rebuilt = "/".join(parts)
    return f"{root_clean}/{rebuilt}" if root_clean else rebuilt


def strip_root(root: str, key: str) -> str:
    root_clean = root.strip("/")
    if root_clean and key.startswith(root_clean + "/"):
        return key[len(root_clean) + 1 :]
    return key
