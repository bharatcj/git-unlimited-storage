export class GitStoreError extends Error {
  constructor(message, { detail = null, statusCode = 500, code = 'gitstore_error' } = {}) {
    super(detail ? `${message} (${detail})` : message);
    this.name = new.target.name;
    this.message_ = message;
    this.detail = detail;
    this.statusCode = statusCode;
    this.code = code;
  }
}

export class ConfigError extends GitStoreError {
  constructor(message, options = {}) {
    super(message, { ...options, statusCode: 500, code: 'config_error' });
  }
}

export class ValidationError extends GitStoreError {
  constructor(message, options = {}) {
    super(message, { ...options, statusCode: 400, code: 'validation_error' });
  }
}

export class PayloadTooLarge extends GitStoreError {
  constructor(message, options = {}) {
    super(message, { ...options, statusCode: 413, code: 'payload_too_large' });
  }
}

export class ObjectNotFound extends GitStoreError {
  constructor(message, options = {}) {
    super(message, { ...options, statusCode: 404, code: 'object_not_found' });
  }
}

export class ConflictError extends GitStoreError {
  constructor(message, options = {}) {
    super(message, { ...options, statusCode: 409, code: 'conflict' });
  }
}

export class RateLimited extends GitStoreError {
  constructor(message, { retryAfter = null, ...options } = {}) {
    super(message, { ...options, statusCode: 429, code: 'rate_limited' });
    this.retryAfter = retryAfter;
  }
}

export class UpstreamError extends GitStoreError {
  constructor(message, options = {}) {
    super(message, { ...options, statusCode: 502, code: 'upstream_error' });
  }
}
