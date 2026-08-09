# Security policy

## Reporting a vulnerability

Do not open a public issue.

Use GitHub's private reporting on the
[Security tab](https://github.com/bharatcj/git-unlimited-storage/security/advisories/new),
or email **bharatchijay@gmail.com** with `git-unlimited-storage` in the subject.

Include what the issue is, how to reproduce it, and what an attacker gets out of
it. You will get an acknowledgement within seventy two hours and an assessment
within a week. Fixes for anything that lets a hostile upload through are treated
as urgent.

Credit is given in the release notes unless you would rather stay anonymous.

## Scope

In scope:

- Bypassing upload validation, including a payload that is accepted while being a
  different format from the one detected.
- Path traversal or key manipulation on the read or write path.
- Signed link forgery, replay past expiry, or signature reuse across keys.
- Token leakage through an error message, a log line, or a response header.
- Anything that lets one tenant read another tenant's objects in the reference
  servers.

Out of scope:

- Configuration mistakes, most importantly a storage repository left public. The
  library warns loudly and `doctor` exits non-zero, but it cannot stop you.
- GitHub's own rate limits, quotas and availability.
- Tokens leaked by committing a `.env` file. Rotate the token; git history is
  forever.

## If you leaked a token

1. Revoke it at **Settings → Developer settings → Personal access tokens**. Do
   this before anything else.
2. Issue a new fine grained token scoped to the storage repository alone.
3. Update your environment and redeploy.
4. Read the repository's commit history for writes you did not make.
5. If the token was ever committed, assume it was harvested within minutes.
   Public repositories are scanned continuously by people who are not on your side.

## If the storage repository was public

Treat every file in it as leaked, including files you already deleted.

1. Make it private now.
2. Assume forks, mirrors, search engine caches and archive sites hold copies.
3. Rotate anything sensitive the files contained.
4. Notify affected users if the data warrants it, and follow whatever breach
   obligation applies where you operate.
5. Only then look at how it became public, and add `doctor` to your CI so it
   cannot happen twice.

## Hardening the reference servers

The example servers demonstrate the storage layer. Before production, add
authentication that fits your application, per user upload rate limiting, request
size limits at the reverse proxy, structured logging with tokens redacted, and a
separate cookieless domain for user uploaded content.
