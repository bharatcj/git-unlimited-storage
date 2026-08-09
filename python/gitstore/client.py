import asyncio
import base64
import random
from collections.abc import AsyncIterator, Iterable, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx

from .config import GitStoreConfig
from .errors import (
    ConflictError,
    ObjectNotFound,
    RateLimited,
    UpstreamError,
    ValidationError,
)
from .keys import build_key, digest, parse_key, strip_root
from .validation import BINARY, DOCUMENT, IMAGE, Detected, inspect, inspect_auto

API_VERSION = "2022-11-28"
USER_AGENT = "gitstore-python"
FILE_MODE = "100644"
RETRYABLE_STATUS = {409, 422, 429, 500, 502, 503, 504}


@dataclass(frozen=True)
class StoredObject:
    key: str
    size: int
    ext: str
    media_type: str
    kind: str
    checksum: str
    blob_sha: str
    commit_sha: str | None
    raw_url: str
    cdn_url: str | None
    public_path: str


@dataclass(frozen=True)
class ObjectInfo:
    key: str
    size: int
    blob_sha: str
    raw_url: str


@dataclass(frozen=True)
class RepoUsage:
    repo: str
    private: bool
    size_bytes: int
    default_branch: str


@dataclass(frozen=True)
class PendingUpload:
    data: bytes
    folder: str = "uploads"
    filename: str | None = None
    content_type: str | None = None
    kind: str = "auto"
    key: str | None = None


class GitStore:
    def __init__(self, config: GitStoreConfig, client: httpx.AsyncClient | None = None):
        self.config = config
        self._client = client
        self._owns_client = client is None
        self._write_lock = asyncio.Lock()

    async def __aenter__(self) -> "GitStore":
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._client is not None and self._owns_client:
            await self._client.aclose()
            self._client = None

    @property
    def http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(self.config.timeout))
            self._owns_client = True
        return self._client

    def _headers(self, accept: str = "application/vnd.github+json") -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.config.token}",
            "Accept": accept,
            "X-GitHub-Api-Version": API_VERSION,
            "User-Agent": USER_AGENT,
        }
        headers.update(self.config.extra_headers)
        return headers

    def _repo_url(self) -> str:
        return f"{self.config.api_base.rstrip('/')}/repos/{self.config.repo}"

    def _api_url(self, path: str) -> str:
        return f"{self._repo_url()}/{path.lstrip('/')}"

    def _encode_path(self, key: str) -> str:
        return quote(key, safe="/")

    def raw_url(self, key: str) -> str:
        base = self.config.raw_base.rstrip("/")
        return f"{base}/{self.config.repo}/{self.config.branch}/{self._encode_path(key)}"

    def cdn_url(self, key: str, ref: str | None = None) -> str | None:
        if not self.config.public_repo:
            return None
        base = self.config.cdn_base.rstrip("/")
        pin = ref or self.config.branch
        return f"{base}/{self.config.repo}@{pin}/{self._encode_path(key)}"

    def public_path(self, key: str) -> str:
        return "/" + strip_root(self.config.normalized_root, key)

    @staticmethod
    def _retry_after(response: httpx.Response) -> float | None:
        header = response.headers.get("retry-after")
        if header:
            try:
                return float(header)
            except ValueError:
                return None
        if response.headers.get("x-ratelimit-remaining") == "0":
            return 60.0
        return None

    def _raise_for_status(self, response: httpx.Response, key: str | None = None) -> None:
        if response.status_code < 400:
            return
        if response.status_code == 404:
            raise ObjectNotFound(f"No object stored at {key}" if key else "Object not found")
        if response.status_code in (401, 403) and "rate limit" in response.text.lower():
            raise RateLimited(
                "GitHub rate limited this token",
                retry_after=self._retry_after(response),
                detail=response.text[:200],
            )
        if response.status_code in (401, 403):
            raise UpstreamError(
                "GitHub rejected the credentials for this repository",
                detail=response.text[:200],
            )
        if response.status_code == 409:
            raise ConflictError(
                "The branch moved while writing, retry the operation",
                detail=response.text[:200],
            )
        if response.status_code == 422:
            raise UpstreamError("GitHub rejected the payload", detail=response.text[:200])
        raise UpstreamError(
            f"GitHub responded with {response.status_code}",
            detail=response.text[:200],
        )

    async def _request(
        self,
        method: str,
        url: str,
        *,
        json: dict[str, Any] | None = None,
        accept: str = "application/vnd.github+json",
        allow_404: bool = False,
        key: str | None = None,
    ) -> httpx.Response:
        attempt = 0
        while True:
            try:
                response = await self.http.request(
                    method, url, json=json, headers=self._headers(accept)
                )
            except httpx.HTTPError as exc:
                if attempt >= self.config.retries:
                    raise UpstreamError("Could not reach GitHub", detail=str(exc)) from exc
                await self._backoff(attempt, None)
                attempt += 1
                continue

            if allow_404 and response.status_code == 404:
                return response
            if response.status_code < 400:
                return response
            if response.status_code in RETRYABLE_STATUS and attempt < self.config.retries:
                await self._backoff(attempt, self._retry_after(response))
                attempt += 1
                continue
            self._raise_for_status(response, key)

    async def _backoff(self, attempt: int, retry_after: float | None) -> None:
        if retry_after is not None:
            delay = min(retry_after, 60.0)
        else:
            delay = min(2**attempt, 16) * (0.5 + random.random() / 2)
        await asyncio.sleep(delay)

    def _detect(self, data: bytes, content_type: str | None, kind: str) -> Detected:
        if kind == "auto":
            return inspect_auto(
                data,
                declared_content_type=content_type,
                kinds=(IMAGE, DOCUMENT),
                max_bytes=self.config.max_bytes,
            )
        return inspect(
            data,
            declared_content_type=content_type,
            kind=kind,
            max_bytes=self.config.max_bytes,
        )

    def _resolve_key(self, data: bytes, detected: Detected, upload: PendingUpload) -> str:
        if upload.key:
            return parse_key(self.config.normalized_root, upload.key)
        return build_key(
            self.config.normalized_root,
            upload.folder,
            detected.ext,
            raw=data,
            filename=upload.filename,
            shard_by_date=self.config.shard_by_date,
            content_addressed=self.config.content_addressed,
        )

    def _stored(
        self,
        key: str,
        data: bytes,
        detected: Detected,
        blob_sha: str,
        commit_sha: str | None,
    ) -> StoredObject:
        return StoredObject(
            key=key,
            size=len(data),
            ext=detected.ext,
            media_type=detected.media_type,
            kind=detected.kind,
            checksum=digest(data),
            blob_sha=blob_sha,
            commit_sha=commit_sha,
            raw_url=self.raw_url(key),
            cdn_url=self.cdn_url(key),
            public_path=self.public_path(key),
        )

    async def put(
        self,
        data: bytes,
        folder: str = "uploads",
        *,
        filename: str | None = None,
        content_type: str | None = None,
        kind: str = "auto",
        key: str | None = None,
        message: str | None = None,
    ) -> StoredObject:
        upload = PendingUpload(
            data=data,
            folder=folder,
            filename=filename,
            content_type=content_type,
            kind=kind,
            key=key,
        )
        detected = self._detect(data, content_type, kind)
        object_key = self._resolve_key(data, detected, upload)

        if self.config.content_addressed and key is None:
            existing = await self.head(object_key)
            if existing is not None and existing.size == len(data):
                return self._stored(object_key, data, detected, existing.blob_sha, None)

        payload: dict[str, Any] = {
            "message": message or f"store {strip_root(self.config.normalized_root, object_key)}",
            "content": base64.b64encode(data).decode(),
            "branch": self.config.branch,
            "committer": {
                "name": self.config.committer_name,
                "email": self.config.committer_email,
            },
        }

        async with self._write_lock:
            current = await self.head(object_key)
            if current is not None:
                payload["sha"] = current.blob_sha
            response = await self._request(
                "PUT",
                self._api_url(f"contents/{self._encode_path(object_key)}"),
                json=payload,
                key=object_key,
            )

        body = response.json()
        blob_sha = body.get("content", {}).get("sha", "")
        commit_sha = body.get("commit", {}).get("sha")
        return self._stored(object_key, data, detected, blob_sha, commit_sha)

    async def put_many(
        self,
        uploads: Sequence[PendingUpload],
        *,
        message: str | None = None,
    ) -> list[StoredObject]:
        if not uploads:
            return []

        prepared: list[tuple[str, bytes, Detected]] = []
        for upload in uploads:
            detected = self._detect(upload.data, upload.content_type, upload.kind)
            key = self._resolve_key(upload.data, detected, upload)
            prepared.append((key, upload.data, detected))

        async with self._write_lock:
            ref = await self._request(
                "GET", self._api_url(f"git/ref/heads/{quote(self.config.branch, safe='')}")
            )
            base_commit_sha = ref.json()["object"]["sha"]

            base_commit = await self._request(
                "GET", self._api_url(f"git/commits/{base_commit_sha}")
            )
            base_tree_sha = base_commit.json()["tree"]["sha"]

            tree_entries = []
            for key, data, _ in prepared:
                blob = await self._request(
                    "POST",
                    self._api_url("git/blobs"),
                    json={"content": base64.b64encode(data).decode(), "encoding": "base64"},
                )
                tree_entries.append(
                    {
                        "path": key,
                        "mode": FILE_MODE,
                        "type": "blob",
                        "sha": blob.json()["sha"],
                    }
                )

            tree = await self._request(
                "POST",
                self._api_url("git/trees"),
                json={"base_tree": base_tree_sha, "tree": tree_entries},
            )

            commit = await self._request(
                "POST",
                self._api_url("git/commits"),
                json={
                    "message": message or f"store {len(prepared)} objects",
                    "tree": tree.json()["sha"],
                    "parents": [base_commit_sha],
                    "committer": {
                        "name": self.config.committer_name,
                        "email": self.config.committer_email,
                    },
                },
            )
            commit_sha = commit.json()["sha"]

            await self._request(
                "PATCH",
                self._api_url(f"git/refs/heads/{quote(self.config.branch, safe='')}"),
                json={"sha": commit_sha, "force": False},
            )

        return [
            self._stored(key, data, detected, entry["sha"], commit_sha)
            for (key, data, detected), entry in zip(prepared, tree_entries, strict=True)
        ]

    async def head(self, key: str) -> ObjectInfo | None:
        object_key = parse_key(self.config.normalized_root, key)
        response = await self._request(
            "GET",
            self._api_url(f"contents/{self._encode_path(object_key)}")
            + f"?ref={quote(self.config.branch, safe='')}",
            allow_404=True,
            key=object_key,
        )
        if response.status_code == 404:
            return None
        body = response.json()
        if isinstance(body, list):
            raise ValidationError("That key points at a directory, not an object")
        return ObjectInfo(
            key=object_key,
            size=int(body.get("size", 0)),
            blob_sha=body.get("sha", ""),
            raw_url=self.raw_url(object_key),
        )

    async def exists(self, key: str) -> bool:
        return await self.head(key) is not None

    async def get(self, key: str) -> bytes:
        object_key = parse_key(self.config.normalized_root, key)
        try:
            response = await self.http.get(
                self.raw_url(object_key),
                headers={
                    "Authorization": f"Bearer {self.config.token}",
                    "User-Agent": USER_AGENT,
                },
                follow_redirects=True,
            )
        except httpx.HTTPError as exc:
            raise UpstreamError("Could not reach GitHub raw storage", detail=str(exc)) from exc
        if response.status_code == 404:
            raise ObjectNotFound(f"No object stored at {object_key}")
        if response.status_code >= 400:
            raise UpstreamError(f"GitHub raw storage responded with {response.status_code}")
        return response.content

    async def stream(self, key: str, chunk_size: int = 65536) -> AsyncIterator[bytes]:
        object_key = parse_key(self.config.normalized_root, key)
        request = self.http.build_request(
            "GET",
            self.raw_url(object_key),
            headers={
                "Authorization": f"Bearer {self.config.token}",
                "User-Agent": USER_AGENT,
            },
        )
        response = await self.http.send(request, stream=True, follow_redirects=True)
        if response.status_code == 404:
            await response.aclose()
            raise ObjectNotFound(f"No object stored at {object_key}")
        if response.status_code >= 400:
            await response.aclose()
            raise UpstreamError(f"GitHub raw storage responded with {response.status_code}")
        try:
            async for chunk in response.aiter_bytes(chunk_size):
                yield chunk
        finally:
            await response.aclose()

    async def delete(self, key: str, *, message: str | None = None) -> bool:
        object_key = parse_key(self.config.normalized_root, key)
        async with self._write_lock:
            current = await self.head(object_key)
            if current is None:
                return False
            await self._request(
                "DELETE",
                self._api_url(f"contents/{self._encode_path(object_key)}"),
                json={
                    "message": message
                    or f"remove {strip_root(self.config.normalized_root, object_key)}",
                    "sha": current.blob_sha,
                    "branch": self.config.branch,
                    "committer": {
                        "name": self.config.committer_name,
                        "email": self.config.committer_email,
                    },
                },
                key=object_key,
            )
        return True

    async def list(self, prefix: str = "") -> list[ObjectInfo]:
        root = self.config.normalized_root
        target = parse_key(root, prefix) if prefix else root
        response = await self._request(
            "GET",
            self._api_url(f"contents/{self._encode_path(target)}")
            + f"?ref={quote(self.config.branch, safe='')}",
            allow_404=True,
        )
        if response.status_code == 404:
            return []
        body = response.json()
        entries = body if isinstance(body, list) else [body]
        return [
            ObjectInfo(
                key=item["path"],
                size=int(item.get("size", 0)),
                blob_sha=item.get("sha", ""),
                raw_url=self.raw_url(item["path"]),
            )
            for item in entries
            if item.get("type") == "file"
        ]

    async def walk(self, prefix: str = "") -> AsyncIterator[ObjectInfo]:
        response = await self._request(
            "GET",
            self._api_url(f"git/trees/{quote(self.config.branch, safe='')}?recursive=1"),
        )
        body = response.json()
        root = self.config.normalized_root
        scope = parse_key(root, prefix) if prefix else root
        for item in body.get("tree", []):
            if item.get("type") != "blob":
                continue
            path = item.get("path", "")
            if scope and not path.startswith(scope):
                continue
            yield ObjectInfo(
                key=path,
                size=int(item.get("size", 0)),
                blob_sha=item.get("sha", ""),
                raw_url=self.raw_url(path),
            )

    async def usage(self) -> RepoUsage:
        response = await self._request("GET", self._repo_url())
        body = response.json()
        return RepoUsage(
            repo=body.get("full_name", self.config.repo),
            private=bool(body.get("private", False)),
            size_bytes=int(body.get("size", 0)) * 1024,
            default_branch=body.get("default_branch", self.config.branch),
        )

    async def assert_private(self) -> None:
        info = await self.usage()
        if not info.private and not self.config.public_repo:
            raise ValidationError(
                f"{info.repo} is a public repository. "
                "Make it private or set public_repo=True if the files really are public."
            )


def collect(items: Iterable[PendingUpload]) -> list[PendingUpload]:
    return list(items)


__all__ = [
    "BINARY",
    "GitStore",
    "ObjectInfo",
    "PendingUpload",
    "RepoUsage",
    "StoredObject",
    "collect",
]
