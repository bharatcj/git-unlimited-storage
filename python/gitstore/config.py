import os
from dataclasses import dataclass, field, replace

from .errors import ConfigError

DEFAULT_API_BASE = "https://api.github.com"
DEFAULT_RAW_BASE = "https://raw.githubusercontent.com"
DEFAULT_CDN_BASE = "https://cdn.jsdelivr.net/gh"
DEFAULT_MAX_BYTES = 25 * 1024 * 1024
HARD_BLOB_LIMIT = 100 * 1024 * 1024


def _env_bool(raw: str | None, fallback: bool) -> bool:
    if raw is None or raw == "":
        return fallback
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(raw: str | None, fallback: int) -> int:
    if raw is None or raw == "":
        return fallback
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"Expected an integer, got {raw!r}") from exc


def _env_float(raw: str | None, fallback: float) -> float:
    if raw is None or raw == "":
        return fallback
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigError(f"Expected a number, got {raw!r}") from exc


@dataclass(frozen=True)
class GitStoreConfig:
    token: str
    repo: str
    branch: str = "main"
    root: str = "media"
    max_bytes: int = DEFAULT_MAX_BYTES
    timeout: float = 30.0
    retries: int = 3
    committer_name: str = "gitstore"
    committer_email: str = "gitstore@users.noreply.github.com"
    public_repo: bool = False
    shard_by_date: bool = True
    content_addressed: bool = False
    signing_secret: str = ""
    api_base: str = DEFAULT_API_BASE
    raw_base: str = DEFAULT_RAW_BASE
    cdn_base: str = DEFAULT_CDN_BASE
    extra_headers: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.token:
            raise ConfigError("A GitHub token is required")
        if not self.repo or self.repo.count("/") != 1:
            raise ConfigError("repo must look like 'owner/name'")
        owner, name = self.repo.split("/")
        if not owner or not name:
            raise ConfigError("repo must look like 'owner/name'")
        if not self.branch:
            raise ConfigError("branch cannot be empty")
        if self.max_bytes <= 0:
            raise ConfigError("max_bytes must be positive")
        if self.max_bytes > HARD_BLOB_LIMIT:
            raise ConfigError("max_bytes cannot exceed the 100 MB GitHub blob ceiling")
        if self.retries < 0:
            raise ConfigError("retries cannot be negative")

    @property
    def owner(self) -> str:
        return self.repo.split("/")[0]

    @property
    def name(self) -> str:
        return self.repo.split("/")[1]

    @property
    def normalized_root(self) -> str:
        return self.root.strip("/")

    def with_overrides(self, **changes) -> "GitStoreConfig":
        return replace(self, **changes)

    @classmethod
    def from_env(
        cls,
        prefix: str = "GITSTORE_",
        environ: dict[str, str] | None = None,
    ) -> "GitStoreConfig":
        env = environ if environ is not None else os.environ

        def read(key: str) -> str | None:
            return env.get(prefix + key)

        token = read("TOKEN") or env.get("GITHUB_TOKEN") or ""
        repo = read("REPO") or ""
        if not token:
            raise ConfigError(f"Set {prefix}TOKEN to a GitHub token with contents write access")
        if not repo:
            raise ConfigError(
                f"Set {prefix}REPO to the private storage repository, e.g. owner/name"
            )

        return cls(
            token=token,
            repo=repo,
            branch=read("BRANCH") or "main",
            root=read("ROOT") or "media",
            max_bytes=_env_int(read("MAX_BYTES"), DEFAULT_MAX_BYTES),
            timeout=_env_float(read("TIMEOUT"), 30.0),
            retries=_env_int(read("RETRIES"), 3),
            committer_name=read("COMMITTER_NAME") or "gitstore",
            committer_email=read("COMMITTER_EMAIL") or "gitstore@users.noreply.github.com",
            public_repo=_env_bool(read("PUBLIC_REPO"), False),
            shard_by_date=_env_bool(read("SHARD_BY_DATE"), True),
            content_addressed=_env_bool(read("CONTENT_ADDRESSED"), False),
            signing_secret=read("SIGNING_SECRET") or "",
            api_base=read("API_BASE") or DEFAULT_API_BASE,
            raw_base=read("RAW_BASE") or DEFAULT_RAW_BASE,
            cdn_base=read("CDN_BASE") or DEFAULT_CDN_BASE,
        )
