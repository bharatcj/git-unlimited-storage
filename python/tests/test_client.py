import pytest

from gitstore import ObjectNotFound, PendingUpload, ValidationError
from tests.conftest import JPEG_STUB, PDF_STUB, PNG_1PX


async def test_put_stores_and_returns_metadata(store, github):
    stored = await store.put(PNG_1PX, "avatars", content_type="image/png")
    assert stored.key.startswith("media/avatars/")
    assert stored.ext == "png"
    assert stored.media_type == "image/png"
    assert stored.size == len(PNG_1PX)
    assert github.files[stored.key] == PNG_1PX
    assert stored.public_path.startswith("/avatars/")
    assert stored.cdn_url is None


async def test_put_rejects_disguised_payload(store):
    with pytest.raises(ValidationError):
        await store.put(PDF_STUB, "avatars", content_type="image/png", kind="image")


async def test_get_round_trips(store):
    stored = await store.put(JPEG_STUB, "gallery")
    assert await store.get(stored.key) == JPEG_STUB


async def test_get_missing_raises(store):
    with pytest.raises(ObjectNotFound):
        await store.get("gallery/missing.png")


async def test_head_and_exists(store):
    stored = await store.put(PNG_1PX, "gallery")
    info = await store.head(stored.key)
    assert info is not None
    assert info.size == len(PNG_1PX)
    assert await store.exists(stored.key) is True
    assert await store.exists("gallery/nope.png") is False


async def test_overwrite_supplies_existing_sha(store, github):
    first = await store.put(PNG_1PX, "avatars")
    second = await store.put(JPEG_STUB, "avatars", key=first.key, kind="image")
    assert second.key == first.key
    assert github.files[first.key] == JPEG_STUB


async def test_delete_removes_object(store, github):
    stored = await store.put(PNG_1PX, "avatars")
    assert await store.delete(stored.key) is True
    assert stored.key not in github.files
    assert await store.delete(stored.key) is False


async def test_list_returns_folder_contents(store):
    await store.put(PNG_1PX, "gallery", filename="one.png")
    await store.put(JPEG_STUB, "gallery", filename="two.jpg")
    entries = await store.list("gallery")
    assert len(entries) == 2
    assert all(entry.key.startswith("media/gallery/") for entry in entries)


async def test_put_many_commits_once(store, github):
    before = github.commits
    results = await store.put_many(
        [
            PendingUpload(data=PNG_1PX, folder="gallery"),
            PendingUpload(data=JPEG_STUB, folder="gallery"),
            PendingUpload(data=PDF_STUB, folder="docs", kind="document"),
        ]
    )
    assert len(results) == 3
    assert github.commits == before + 1
    for result in results:
        assert github.files[result.key]


async def test_stream_yields_bytes(store):
    stored = await store.put(PNG_1PX, "gallery")
    chunks = [chunk async for chunk in store.stream(stored.key)]
    assert b"".join(chunks) == PNG_1PX


async def test_usage_reports_private_repo(store):
    usage = await store.usage()
    assert usage.private is True
    await store.assert_private()


async def test_traversal_key_is_rejected(store):
    with pytest.raises(ValidationError):
        await store.get("../../.git/config")


async def test_cdn_url_for_public_repo(config, github):
    import httpx

    from gitstore import GitStore

    public = config.with_overrides(public_repo=True)
    transport = httpx.MockTransport(github.handler)
    async with httpx.AsyncClient(transport=transport) as client:
        store = GitStore(public, client=client)
        stored = await store.put(PNG_1PX, "public")
        assert stored.cdn_url is not None
        assert stored.cdn_url.startswith("https://cdn.jsdelivr.net/gh/acme/storage@main/")
