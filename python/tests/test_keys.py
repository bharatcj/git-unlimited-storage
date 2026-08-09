import pytest

from gitstore import ValidationError, build_key, parse_key, slugify, strip_root


def test_slugify_strips_unsafe_characters():
    assert slugify("My Photo (2024)!.png") == "my-photo-2024-.png"


def test_build_key_uses_root_and_folder():
    key = build_key("media", "avatars", "png", shard_by_date=False)
    assert key.startswith("media/avatars/")
    assert key.endswith(".png")


def test_build_key_shards_by_date():
    key = build_key("media", "gallery", "jpg", shard_by_date=True)
    parts = key.split("/")
    assert parts[0] == "media"
    assert parts[1] == "gallery"
    assert len(parts) == 5


def test_content_addressed_keys_are_stable():
    options = {"raw": b"same bytes", "content_addressed": True, "shard_by_date": False}
    assert build_key("media", "docs", "pdf", **options) == build_key(
        "media", "docs", "pdf", **options
    )


def test_build_key_rejects_traversal_folder():
    with pytest.raises(ValidationError):
        build_key("media", "../../etc", "png")


def test_parse_key_prefixes_root_once():
    assert parse_key("media", "avatars/a.png") == "media/avatars/a.png"
    assert parse_key("media", "media/avatars/a.png") == "media/avatars/a.png"
    assert parse_key("media", "media/media/avatars/a.png") == "media/avatars/a.png"


def test_parse_key_blocks_traversal():
    with pytest.raises(ValidationError):
        parse_key("media", "../../.git/config")


def test_parse_key_enforces_allowed_folders():
    with pytest.raises(ValidationError):
        parse_key("media", "secrets/a.png", allowed_folders={"avatars"})
    assert parse_key("media", "avatars/a.png", allowed_folders={"avatars"})


def test_strip_root():
    assert strip_root("media", "media/avatars/a.png") == "avatars/a.png"
    assert strip_root("media", "avatars/a.png") == "avatars/a.png"
