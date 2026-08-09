import asyncio
import threading
from collections.abc import Coroutine, Iterator, Sequence
from typing import Any, TypeVar

from .client import GitStore, ObjectInfo, PendingUpload, RepoUsage, StoredObject
from .config import GitStoreConfig

T = TypeVar("T")


class _LoopThread:
    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def run(self, coro: Coroutine[Any, Any, T]) -> T:
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result()

    def stop(self) -> None:
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(timeout=5)
        self.loop.close()


class SyncGitStore:
    def __init__(self, config: GitStoreConfig):
        self._runner = _LoopThread()
        self._store = self._runner.run(self._build(config))

    @staticmethod
    async def _build(config: GitStoreConfig) -> GitStore:
        return GitStore(config)

    def __enter__(self) -> "SyncGitStore":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._runner.run(self._store.aclose())
        self._runner.stop()

    @property
    def config(self) -> GitStoreConfig:
        return self._store.config

    def put(self, data: bytes, folder: str = "uploads", **kwargs: Any) -> StoredObject:
        return self._runner.run(self._store.put(data, folder, **kwargs))

    def put_many(self, uploads: Sequence[PendingUpload], **kwargs: Any) -> list[StoredObject]:
        return self._runner.run(self._store.put_many(uploads, **kwargs))

    def get(self, key: str) -> bytes:
        return self._runner.run(self._store.get(key))

    def head(self, key: str) -> ObjectInfo | None:
        return self._runner.run(self._store.head(key))

    def exists(self, key: str) -> bool:
        return self._runner.run(self._store.exists(key))

    def delete(self, key: str, **kwargs: Any) -> bool:
        return self._runner.run(self._store.delete(key, **kwargs))

    def list(self, prefix: str = "") -> list[ObjectInfo]:
        return self._runner.run(self._store.list(prefix))

    def walk(self, prefix: str = "") -> Iterator[ObjectInfo]:
        async def drain() -> list[ObjectInfo]:
            return [item async for item in self._store.walk(prefix)]

        return iter(self._runner.run(drain()))

    def usage(self) -> RepoUsage:
        return self._runner.run(self._store.usage())

    def assert_private(self) -> None:
        self._runner.run(self._store.assert_private())

    def raw_url(self, key: str) -> str:
        return self._store.raw_url(key)

    def cdn_url(self, key: str, ref: str | None = None) -> str | None:
        return self._store.cdn_url(key, ref)

    def public_path(self, key: str) -> str:
        return self._store.public_path(key)
