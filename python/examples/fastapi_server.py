import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse

from gitstore import GitStore, GitStoreConfig, GitStoreError, signed_path, verify_key
from gitstore.keys import parse_key

PUBLIC_FOLDERS = {"gallery", "avatars", "public"}
PRIVATE_FOLDERS = {"documents", "invoices"}
SERVED_FOLDERS = PUBLIC_FOLDERS | PRIVATE_FOLDERS
UPLOAD_KEY = os.environ.get("DEMO_UPLOAD_KEY", "change-me")

config = GitStoreConfig.from_env()
store = GitStore(config)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await store.assert_private()
    yield
    await store.aclose()


app = FastAPI(title="gitstore media service", lifespan=lifespan)


def require_upload_key(x_api_key: str = Header(default="")) -> None:
    if x_api_key != UPLOAD_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")


@app.exception_handler(GitStoreError)
async def gitstore_error_handler(_request, exc: GitStoreError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.code, "message": exc.message},
    )


@app.post("/uploads", dependencies=[Depends(require_upload_key)])
async def upload(folder: str = Form("gallery"), file: UploadFile = File(...)):
    if folder not in SERVED_FOLDERS:
        raise HTTPException(status_code=400, detail="Unknown folder")

    data = await file.read()
    stored = await store.put(
        data,
        folder,
        filename=file.filename,
        content_type=file.content_type,
        kind="auto",
    )

    body = {
        "key": stored.key,
        "size": stored.size,
        "type": stored.media_type,
        "checksum": stored.checksum,
        "url": f"/media{stored.public_path}",
    }

    if folder in PRIVATE_FOLDERS and config.signing_secret:
        body["url"] = signed_path(
            "/media",
            stored.key,
            config.signing_secret,
            ttl_seconds=900,
            path=stored.public_path,
        )

    return body


@app.get("/media/{media_path:path}")
async def serve(
    media_path: str,
    expires: str | None = Query(default=None),
    signature: str | None = Query(default=None),
):
    key = parse_key(config.normalized_root, media_path, allowed_folders=SERVED_FOLDERS)
    folder = key.split("/")[1] if "/" in key else ""

    if folder in PRIVATE_FOLDERS:
        if not config.signing_secret:
            raise HTTPException(status_code=403, detail="Private media requires a signing secret")
        verify_key(key, config.signing_secret, signature or "", expires or 0)

    info = await store.head(key)
    if info is None:
        raise HTTPException(status_code=404, detail="Media not found")

    cache = (
        "public, max-age=31536000, immutable"
        if folder in PUBLIC_FOLDERS
        else "private, no-store"
    )

    return StreamingResponse(
        store.stream(key),
        media_type=_media_type_for(key),
        headers={
            "Cache-Control": cache,
            "Content-Length": str(info.size),
            "ETag": f'"{info.blob_sha}"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@app.delete("/media/{media_path:path}", dependencies=[Depends(require_upload_key)])
async def remove(media_path: str):
    key = parse_key(config.normalized_root, media_path, allowed_folders=SERVED_FOLDERS)
    removed = await store.delete(key)
    if not removed:
        raise HTTPException(status_code=404, detail="Media not found")
    return {"deleted": key}


@app.get("/health")
async def health():
    usage = await store.usage()
    return {
        "repo": usage.repo,
        "private": usage.private,
        "megabytes": round(usage.size_bytes / 1024 / 1024, 2),
    }


def _media_type_for(key: str) -> str:
    from gitstore.validation import EXTENSION_MEDIA_TYPES

    ext = key.rsplit(".", 1)[-1].lower()
    return EXTENSION_MEDIA_TYPES.get(ext, "application/octet-stream")
