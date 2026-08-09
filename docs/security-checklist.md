# Security checklist

Work down the list. Everything here has burned somebody.

## The repository

- [ ] **The storage repository is private.** Run `gitstore doctor` and confirm
      `private : True`. Wire that command into CI so a public repository fails the
      build.
- [ ] It is a separate repository from your application code.
- [ ] Nobody has forked it. Forks of a repository that was ever public keep their
      copies after you flip it to private.

## The token

- [ ] Fine grained, not classic. Classic `repo` scope reaches every repository you own.
- [ ] Scoped to the storage repository only.
- [ ] Permission is **Contents: read and write** and nothing else.
- [ ] It has an expiry date and a calendar reminder to rotate it.
- [ ] It lives in an environment variable or a secret manager, never in code,
      never in a client bundle, never in a mobile app binary.
- [ ] `.env` is in `.gitignore` and was never committed. If it was, rotate the
      token now, because git history is forever.

## Uploads

- [ ] Every upload passes through `inspect`. The library reads magic bytes and
      refuses a payload whose real format does not match what was declared.
- [ ] SVG is rejected. It is a script container wearing an image costume.
- [ ] Images and PDFs are scanned for embedded `<script>`, `<?php` and friends,
      which stops the polyglot trick where a valid JPEG is also a working shell.
- [ ] `max_bytes` is set to something your server can actually hold in memory.
- [ ] Upload endpoints require authentication and are rate limited. The library
      protects the storage, not the door.

## Paths

- [ ] User input never becomes a path. Filenames are slugified, suffixed with
      random bytes, and traversal sequences are rejected rather than stripped.
- [ ] The serving route validates the key with `parse_key` and an allowlist of
      folders, so `../../.git/config` cannot be requested.

## Serving

- [ ] The token is never sent to a browser. Files are proxied by your server.
- [ ] Responses set `X-Content-Type-Options: nosniff`.
- [ ] Responses set `Content-Security-Policy: default-src 'none'; sandbox`, so
      anything that slipped through cannot execute in your origin.
- [ ] `Content-Type` comes from the detected format, not from the request.
- [ ] Private folders require a signed, time limited link. Public folders are
      cacheable and immutable.
- [ ] User uploads are served from a domain that holds no session cookies, if you
      can arrange it. A separate subdomain is the cheap version of this.

## Deletion

- [ ] You understand that `delete` removes the file from the branch but not from
      history. Read [deleting-files.md](deleting-files.md) before promising a user
      that something is gone.
- [ ] If you handle data subject deletion requests, you have a documented
      procedure that actually rewrites history, or you encrypt at rest so that
      destroying the key is destruction enough.

## Monitoring

- [ ] Something watches repository size and warns before 1 GB.
- [ ] `RateLimited` errors are logged and alerted, not swallowed.
- [ ] Commit history is reviewed occasionally. It is the audit log you already have.
