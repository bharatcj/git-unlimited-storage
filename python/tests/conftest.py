import base64
import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gitstore import GitStore, GitStoreConfig  # noqa: E402

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAE"
    "hQGAhKmMIQAAAABJRU5ErkJggg=="
)
JPEG_STUB = b"\xff\xd8\xff\xe0" + b"\x00\x10JFIF\x00" + b"\x00" * 48
PDF_STUB = b"%PDF-1.4\n" + b"0" * 64
SVG_STUB = b'<svg xmlns="http://www.w3.org/2000/svg"><rect width="10" height="10"/></svg>'


class FakeGitHub:
    def __init__(self, repo: str = "acme/storage", branch: str = "main"):
        self.repo = repo
        self.branch = branch
        self.files: dict[str, bytes] = {}
        self.commits = 0
        self.blob_counter = 0
        self.requests: list[tuple[str, str]] = []

    def _sha(self, key: str) -> str:
        return f"blob{abs(hash(key)) % 10**12:012d}"

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append((request.method, str(request.url)))
        url = request.url
        path = url.path

        if url.host == "raw.githubusercontent.com":
            key = path.split(f"/{self.repo}/{self.branch}/", 1)[-1]
            if key not in self.files:
                return httpx.Response(404, text="Not Found")
            return httpx.Response(200, content=self.files[key])

        prefix = f"/repos/{self.repo}"
        if not path.startswith(prefix):
            return httpx.Response(404, json={"message": "Not Found"})
        rest = path[len(prefix) :].lstrip("/")

        if rest == "":
            return httpx.Response(
                200,
                json={
                    "full_name": self.repo,
                    "private": True,
                    "size": sum(len(v) for v in self.files.values()) // 1024,
                    "default_branch": self.branch,
                },
            )

        if rest.startswith("contents/"):
            key = rest[len("contents/") :]
            return self._contents(request, key)

        if rest.startswith("git/"):
            return self._git(request, rest[len("git/") :])

        return httpx.Response(404, json={"message": "Not Found"})

    def _contents(self, request: httpx.Request, key: str) -> httpx.Response:
        if request.method == "GET":
            if key in self.files:
                return httpx.Response(
                    200,
                    json={
                        "path": key,
                        "sha": self._sha(key),
                        "size": len(self.files[key]),
                        "type": "file",
                    },
                )
            children = [k for k in self.files if k.startswith(key.rstrip("/") + "/")]
            if children:
                return httpx.Response(
                    200,
                    json=[
                        {
                            "path": child,
                            "sha": self._sha(child),
                            "size": len(self.files[child]),
                            "type": "file",
                        }
                        for child in sorted(children)
                    ],
                )
            return httpx.Response(404, json={"message": "Not Found"})

        body = json.loads(request.content or b"{}")

        if request.method == "PUT":
            if key in self.files and body.get("sha") != self._sha(key):
                return httpx.Response(409, json={"message": "sha mismatch"})
            self.files[key] = base64.b64decode(body["content"])
            self.commits += 1
            return httpx.Response(
                201,
                json={
                    "content": {"path": key, "sha": self._sha(key), "size": len(self.files[key])},
                    "commit": {"sha": f"commit{self.commits:08d}"},
                },
            )

        if request.method == "DELETE":
            if key not in self.files:
                return httpx.Response(404, json={"message": "Not Found"})
            del self.files[key]
            self.commits += 1
            return httpx.Response(200, json={"commit": {"sha": f"commit{self.commits:08d}"}})

        return httpx.Response(405, json={"message": "Method Not Allowed"})

    def _git(self, request: httpx.Request, rest: str) -> httpx.Response:
        if rest.startswith("ref/heads/"):
            return httpx.Response(200, json={"object": {"sha": "basecommit"}})
        if rest.startswith("commits/") and request.method == "GET":
            return httpx.Response(200, json={"tree": {"sha": "basetree"}})
        if rest == "blobs" and request.method == "POST":
            body = json.loads(request.content)
            self.blob_counter += 1
            sha = f"newblob{self.blob_counter:06d}"
            self._pending = getattr(self, "_pending", {})
            self._pending[sha] = base64.b64decode(body["content"])
            return httpx.Response(201, json={"sha": sha})
        if rest == "trees" and request.method == "POST":
            body = json.loads(request.content)
            for entry in body["tree"]:
                self.files[entry["path"]] = self._pending[entry["sha"]]
            return httpx.Response(201, json={"sha": "newtree"})
        if rest == "commits" and request.method == "POST":
            self.commits += 1
            return httpx.Response(201, json={"sha": f"commit{self.commits:08d}"})
        if rest.startswith("refs/heads/") and request.method == "PATCH":
            return httpx.Response(200, json={"object": {"sha": f"commit{self.commits:08d}"}})
        return httpx.Response(404, json={"message": "Not Found"})


@pytest.fixture
def github() -> FakeGitHub:
    return FakeGitHub()


@pytest.fixture
def config() -> GitStoreConfig:
    return GitStoreConfig(
        token="test-token",
        repo="acme/storage",
        branch="main",
        root="media",
        retries=0,
        shard_by_date=False,
    )


@pytest.fixture
async def store(config: GitStoreConfig, github: FakeGitHub):
    transport = httpx.MockTransport(github.handler)
    async with httpx.AsyncClient(transport=transport) as client:
        yield GitStore(config, client=client)
