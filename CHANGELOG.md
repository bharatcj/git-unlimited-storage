# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-08-10

First public release. Python and Node implementations with identical behaviour.

### Added

- `GitStore` client with `put`, `put_many`, `get`, `stream`, `head`, `exists`,
  `delete`, `list`, `walk`, `usage` and `assert_private`.
- Batch writes through the Git Data API, so any number of files land in a single
  commit and cost one request against the write rate limit.
- Magic byte validation for JPEG, PNG, WebP, GIF, BMP, TIFF, AVIF, HEIC, PDF,
  MP3, WAV, OGG, MP4, WebM and ZIP, with SVG and other active content refused.
- Polyglot detection that rejects images and documents carrying `<script>`,
  `<?php` or embedded markup.
- Key generation with slugified filenames, random suffixes, `YYYY/MM` sharding and
  optional SHA-256 content addressing.
- Path traversal rejection on both the read and the write path.
- Serialized writes, because GitHub refuses concurrent writes to one repository.
- Retries with exponential backoff and jitter that honour `Retry-After`.
- HMAC signed, time limited URLs for private objects.
- jsDelivr URL generation for repositories that are deliberately public.
- `SyncGitStore`, a blocking client for codebases that are not async.
- Command line tool with `put`, `get`, `ls`, `rm`, `url` and `doctor`.
- FastAPI and Express reference services covering upload, delete, streaming proxy
  and signed links.
- 77 tests across both implementations, all running offline.
- Documentation covering setup, internals, configuration, serving, limits,
  security and deletion.
