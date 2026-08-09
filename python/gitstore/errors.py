class GitStoreError(Exception):
    status_code = 500
    code = "gitstore_error"

    def __init__(self, message: str, *, detail: str | None = None):
        super().__init__(message)
        self.message = message
        self.detail = detail

    def __str__(self) -> str:
        if self.detail:
            return f"{self.message} ({self.detail})"
        return self.message


class ConfigError(GitStoreError):
    status_code = 500
    code = "config_error"


class ValidationError(GitStoreError):
    status_code = 400
    code = "validation_error"


class PayloadTooLarge(GitStoreError):
    status_code = 413
    code = "payload_too_large"


class ObjectNotFound(GitStoreError):
    status_code = 404
    code = "object_not_found"


class RateLimited(GitStoreError):
    status_code = 429
    code = "rate_limited"

    def __init__(
        self,
        message: str,
        *,
        retry_after: float | None = None,
        detail: str | None = None,
    ):
        super().__init__(message, detail=detail)
        self.retry_after = retry_after


class UpstreamError(GitStoreError):
    status_code = 502
    code = "upstream_error"


class ConflictError(GitStoreError):
    status_code = 409
    code = "conflict"
