# gitstore for Python

A small async client that turns a **private** GitHub repository into a file storage backend.

Requires Python 3.10 or newer. The only runtime dependency is `httpx`.

## Install

```bash
pip install httpx
```

Then copy the `gitstore` package into your project, or install this folder directly:

```bash
pip install "git+https://github.com/bharatcj/git-unlimited-storage.git#subdirectory=python"
```

## Configure

```bash
export GITSTORE_TOKEN=github_pat_your_fine_grained_token
export GITSTORE_REPO=your-username/your-private-storage
export GITSTORE_BRANCH=main
export GITSTORE_ROOT=media
export GITSTORE_MAX_BYTES=26214400
export GITSTORE_SIGNING_SECRET=a-long-random-string
```

Every variable except `GITSTORE_TOKEN` and `GITSTORE_REPO` has a sane default. The full list lives in [docs/configuration.md](../docs/configuration.md).

## Upload

```python
import asyncio
from gitstore import GitStore, GitStoreConfig

async def main():
    async with GitStore(GitStoreConfig.from_env()) as store:
        await store.assert_private()

        with open("headshot.jpg", "rb") as handle:
            stored = await store.put(handle.read(), "avatars", filename="headshot.jpg")

        print(stored.key)
        print(stored.media_type)
        print(stored.checksum)
        print(stored.public_path)

asyncio.run(main())
```

`put` refuses anything whose real bytes do not match an accepted format, so a `.jpg`
that is actually a PHP script never reaches the repository.

## Upload many files in one commit

```python
from gitstore import PendingUpload

items = [
    PendingUpload(data=first_bytes, folder="gallery", filename="one.jpg"),
    PendingUpload(data=second_bytes, folder="gallery", filename="two.png"),
    PendingUpload(data=pdf_bytes, folder="documents", kind="document"),
]

stored = await store.put_many(items, message="import gallery batch")
```

`put_many` uses the Git Data API: blobs, one tree, one commit, one ref update.
Fifty files cost one commit instead of fifty, which matters a lot for rate limits.

## Read

```python
data = await store.get("avatars/2026/08/9f3c.jpg")

async for chunk in store.stream("documents/2026/08/contract.pdf"):
    ...

info = await store.head("avatars/2026/08/9f3c.jpg")
entries = await store.list("gallery")

async for entry in store.walk("gallery"):
    ...
```

## Delete

```python
await store.delete("avatars/2026/08/9f3c.jpg")
```

The blob leaves the working tree but stays in history. See
[docs/deleting-files.md](../docs/deleting-files.md) if you need it gone permanently.

## Sync API

Not every codebase is async. `SyncGitStore` runs the same client on a private
event loop thread and exposes blocking methods.

```python
from gitstore import GitStoreConfig, SyncGitStore

with SyncGitStore(GitStoreConfig.from_env()) as store:
    stored = store.put(open("photo.png", "rb").read(), "gallery")
    print(stored.public_path)
```

## Command line

```bash
python -m gitstore doctor
python -m gitstore put photo.jpg receipt.pdf --folder gallery
python -m gitstore ls gallery --recursive
python -m gitstore url gallery/2026/08/9f3c.jpg
python -m gitstore rm gallery/2026/08/9f3c.jpg
```

`doctor` exits non-zero when the storage repository is public, which makes it a
useful pre-deploy check in CI.

## Serve files

Run the reference service:

```bash
pip install fastapi uvicorn python-multipart
uvicorn examples.fastapi_server:app --reload
```

It exposes upload, delete, a streaming proxy that keeps the token server side, and
signed time-limited links for private folders.

## Errors

Every failure is a `GitStoreError` subclass carrying `status_code` and `code`, so
mapping them onto HTTP responses is a one-liner:

| Exception | Status | When |
| --- | --- | --- |
| `ValidationError` | 400 | bad signature, wrong folder, traversal attempt |
| `ObjectNotFound` | 404 | key is not in the repository |
| `PayloadTooLarge` | 413 | file exceeds `max_bytes` |
| `ConflictError` | 409 | branch moved during a write |
| `RateLimited` | 429 | GitHub throttled the token |
| `UpstreamError` | 502 | GitHub unreachable or refused the request |
| `ConfigError` | 500 | missing or malformed configuration |

## Tests

```bash
pip install pytest pytest-asyncio httpx
python -m pytest
```

The suite runs entirely against an in-memory GitHub built on `httpx.MockTransport`,
so it needs no token and no network.
