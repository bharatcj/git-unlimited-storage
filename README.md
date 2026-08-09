<h1 align="center">git-unlimited-storage</h1>

<p align="center">
  <b>Turn a private GitHub repository into a real file storage backend.</b><br>
  No S3. No Cloudflare R2. No Cloudinary. No card on file. No monthly bill.
</p>

<p align="center">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-000000.svg"></a>
  <a href="python/"><img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-3776AB.svg"></a>
  <a href="node/"><img alt="Node 18+" src="https://img.shields.io/badge/node-18%2B-339933.svg"></a>
  <a href=".github/workflows/ci.yml"><img alt="Tests" src="https://img.shields.io/badge/tests-78%20passing-success.svg"></a>
  <a href="#contributing"><img alt="PRs welcome" src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg"></a>
</p>

---

Every application needs somewhere to put uploaded files. The default answer is an
object store, a billing account, an access key policy and a bill that arrives
whether or not anyone visited your site this month.

There is another answer. A GitHub repository is already a content addressed
object database with an HTTP API in front of it, and you already have unlimited
private repositories. This project is the production grade version of that idea,
extracted from a live application and rewritten so anyone can drop it in.

Two implementations, Python and Node, same behaviour, no runtime dependencies
worth the name.

> ### Read this before you write any code
>
> **The storage repository must be private.**
>
> A public repository is world readable, crawlable, forkable and permanent. Every
> user upload you place in one is exposed the moment it lands, and switching the
> repository to private afterwards does not recall the copies that already exist.
>
> This library refuses to start against a public repository unless you explicitly
> declare that you meant it. `gitstore doctor` checks it in one command, and
> belongs in your CI pipeline.

---

## Contents

- [Why this exists](#why-this-exists)
- [What you get](#what-you-get)
- [Quick start: Python](#quick-start-python)
- [Quick start: Node.js](#quick-start-nodejs)
- [How it works](#how-it-works)
- [Serving files to browsers](#serving-files-to-browsers)
- [What it costs](#what-it-costs)
- [Honest limits](#honest-limits)
- [Security](#security)
- [Documentation](#documentation)
- [Questions people ask](#questions-people-ask)
- [Roadmap](#roadmap)
- [Contributing](#contributing)

---

## Why this exists

The pattern comes out of a production application that needed image and document
storage on a budget of zero. It has been serving avatars, galleries, generated
reports and verification documents from a private repository, behind an
authenticated proxy, without a storage bill.

The interesting part was never the upload call. It was everything around it: the
validation that stops a PHP script wearing a `.jpg` extension, the key layout that
does not collapse at a hundred thousand files, the write serialization that GitHub
quietly requires, the batching that turns fifty commits into one, and the serving
layer that keeps the token out of the browser.

That is what is packaged here, with the application specific parts removed.

## What you get

| | |
| --- | --- |
| **Magic byte validation** | Formats detected from the bytes, never from the extension or the declared type. SVG rejected on purpose. Polyglot files carrying `<script>` or `<?php` rejected. |
| **Safe key generation** | Filenames slugified and randomized, traversal sequences refused rather than stripped, `YYYY/MM` sharding so directories stay small forever. |
| **Batch commits** | `put_many` writes any number of files in a single commit through the Git Data API. Fifty uploads, one entry in the history, one hit against the write limit. |
| **Content addressing** | Optional SHA-256 keys. Identical bytes, identical key, uploaded once. |
| **Write serialization** | GitHub rejects concurrent writes to a repository. Every mutating call goes through a lock in Python and a promise queue in Node. |
| **Backoff that behaves** | Retries on 429, 409, 422 and 5xx, exponential with jitter, honours `Retry-After`. |
| **Streaming reads** | Files stream through your server without buffering, so the token never reaches a browser. |
| **Signed links** | HMAC signed, time limited URLs for private files. No database, no state, no cleanup. |
| **Public CDN mode** | For genuinely public assets, serve from jsDelivr at zero bandwidth cost. |
| **A real CLI** | `put`, `get`, `ls`, `rm`, `url`, and `doctor`, which fails loudly if your storage repository is public. |
| **Free versioning** | Every write is a commit. Your audit log and your undo button were included. |
| **78 tests, no network** | Both suites run against an in-memory GitHub. No token needed to contribute. |

## Quick start: Python

```bash
pip install httpx
```

```bash
export GITSTORE_TOKEN=github_pat_your_fine_grained_token
export GITSTORE_REPO=your-username/your-private-storage
```

```python
import asyncio
from gitstore import GitStore, GitStoreConfig

async def main():
    async with GitStore(GitStoreConfig.from_env()) as store:
        await store.assert_private()

        with open("headshot.jpg", "rb") as handle:
            stored = await store.put(handle.read(), "avatars", filename="headshot.jpg")

        print(stored.key)          # media/avatars/2026/08/headshot-4f2ac91b0d3e.jpg
        print(stored.media_type)   # image/jpeg
        print(stored.public_path)  # /avatars/2026/08/headshot-4f2ac91b0d3e.jpg

asyncio.run(main())
```

There is a synchronous client too, and a FastAPI service that implements upload,
delete, streaming and signed links. See [python/README.md](python/README.md).

## Quick start: Node.js

```bash
npm install github:bharatcj/git-unlimited-storage#main
```

```js
import { readFile } from 'node:fs/promises';
import { GitStore, configFromEnv } from 'gitstore';

const store = new GitStore(configFromEnv());
await store.assertPrivate();

const stored = await store.put(await readFile('headshot.jpg'), 'avatars', {
  filename: 'headshot.jpg',
  contentType: 'image/jpeg',
});

console.log(stored.key);
console.log(stored.mediaType);
console.log(stored.publicPath);
```

Zero dependencies. Node 18 or newer, using the built-in `fetch`. An Express
reference service ships alongside it. See [node/README.md](node/README.md).

## How it works

```mermaid
flowchart LR
    A[Your app] -->|1. validate bytes| B[gitstore]
    B -->|2. PUT contents API| C[(Private GitHub repo)]
    D[Browser] -->|3. GET /media/key| A
    A -->|4. stream with token| C
```

1. Your application hands raw bytes to the library.
2. The library validates them, picks an opaque key, and commits the file.
3. Browsers ask **your** server for the file. They never see GitHub.
4. Your server streams it back using the token only it holds.

Keys look like this:

```
media/avatars/2026/08/headshot-4f2ac91b0d3e.jpg
  |      |       |            |
  |      |       |            opaque, unguessable, never user controlled
  |      |       date shard, keeps directories small
  |      logical bucket
  configurable root
```

The full walkthrough, including the Git Data API batching sequence, is in
[docs/how-it-works.md](docs/how-it-works.md).

## Serving files to browsers

Three options, and the docs are opinionated about which to use.

**Proxy through your own server.** The default. Token stays server side,
repository stays private, URLs live on your domain, and your code owns
authorization. Files get `immutable` cache headers because keys are never reused,
and the blob sha makes a free and correct `ETag`.

**jsDelivr, for public assets only.** A public repository is mirrored at
`https://cdn.jsdelivr.net/gh/OWNER/REPO@main/path` on real CDN edges, free, with
no traffic touching your server. Only for files you would be comfortable seeing on
someone else's website.

**Signed links, for private files that need sharing.** An HMAC over the key and an
expiry, verified on the way in. Good for invoice downloads and emailed documents.
No database row, and the link dies on its own.

Details, headers and caching strategy in [docs/serving-files.md](docs/serving-files.md).

## What it costs

Fifty gigabytes stored, five hundred gigabytes served per month:

| Option | Monthly cost | Setup |
| --- | --- | --- |
| **This, private repository plus your proxy** | **0** | A repository and a token |
| **This, public repository plus jsDelivr** | **0** | A repository |
| Cloudflare R2 | about 0.75 USD | Account, billing, bucket, keys |
| Backblaze B2 plus Cloudflare | about 0.25 USD | Two accounts, billing, bucket, keys |
| Amazon S3 plus CloudFront | about 45 USD | Account, billing, IAM, bucket, distribution |
| Cloudinary, paid tier | about 89 USD | Account, billing |

R2 is genuinely cheap and worth using when you already have the account. The value
here is that there is nothing to sign up for and nobody new in your stack. You
were already trusting GitHub with your source code.

## Honest limits

This is not a universal answer, and pretending otherwise would waste your time.

| Limit | Value |
| --- | --- |
| Single file | 100 MB, hard |
| Repository size | 1 GB recommended, 5 GB is where GitHub starts caring |
| Write requests | about 80 per minute, 500 per hour, per token |
| REST requests | 5,000 per hour, per token |
| jsDelivr per file | 20 MB |

**Good fit:** avatars, product images, thumbnails, generated reports, documents
needing an audit trail, static site assets, anything under a few hundred gigabytes,
and every side project that does not want a billing relationship.

**Wrong tool:** video streaming, files above 100 MB, sustained write rates above a
few per second, storage heading past a terabyte, or data with a residency
requirement.

When you outgrow it the interface maps one to one onto S3 and R2, and because you
were serving from your own `/media/...` route all along, migrating changes no
stored URLs. Full numbers in [docs/limits-and-quotas.md](docs/limits-and-quotas.md).

## Security

File uploads are one of the classic ways an application gets owned. The defaults
here assume the uploader is hostile.

- Formats detected from magic bytes. The extension and the declared content type
  are attacker controlled and are only ever used to catch contradictions.
- SVG refused. It is a script container wearing an image costume.
- Images and PDFs scanned for embedded `<script>`, `<?php`, `<html>` and friends,
  which kills the polyglot trick where a valid JPEG is also a working shell.
- Path traversal rejected, never silently sanitized, on both the write and the
  read path.
- Filenames slugified and suffixed with random bytes, so nothing user controlled
  reaches a path verbatim.
- Reference servers send `X-Content-Type-Options: nosniff` and
  `Content-Security-Policy: default-src 'none'; sandbox`.
- `assert_private` refuses to run against a public repository unless you say
  explicitly that you meant it.

Work through [docs/security-checklist.md](docs/security-checklist.md) before you
ship. Everything on that list has burned somebody.

## Documentation

| Document | What is in it |
| --- | --- |
| [Setup](docs/setup.md) | Private repository, fine grained token, first upload, in ten minutes |
| [How it works](docs/how-it-works.md) | The Contents API, the Git Data API, key layout, free versioning |
| [Configuration](docs/configuration.md) | Every setting, what it does, and when to change it |
| [Serving files](docs/serving-files.md) | Proxy, jsDelivr, signed links, caching, content type handling |
| [Limits and quotas](docs/limits-and-quotas.md) | Real numbers, and when to use something else |
| [Security checklist](docs/security-checklist.md) | The list to work through before you ship |
| [Deleting files](docs/deleting-files.md) | Why git does not forget, and what to do about it |
| [FAQ](docs/faq.md) | The questions that come up every time |

## Questions people ask

**Is using GitHub as a file storage backend allowed?** Keep it related to your
project and reasonable in size and you are doing what plenty of production
applications already do. Using it as a general purpose file locker for unrelated
content is not, and accounts do get suspended for it.

**Does the repository really have to be private?** Yes, unless the files are
genuinely public assets. The mistake is one way, which is why the library
interlocks against it.

**Is GitHub storage actually unlimited?** The number of repositories is. The size
of each one is not. See the limits table above.

**How is this different from Git LFS?** LFS is a paid product with its own storage
and bandwidth quotas. This never clones anything and never touches LFS.

**Will thousands of commits slow it down?** Commit count is cheap. Thousands of
files in one directory is not, which is why keys are sharded by month.

**Can I call it from a browser or a mobile app?** No. The token stays on a server.
Upload through your own authenticated endpoint.

More in [docs/faq.md](docs/faq.md).

## Roadmap

- Go and PHP implementations with the same interface
- Optional local disk cache layer in the reference proxies
- Client side encryption helper, so deletion is provable
- Multi repository sharding for storage past the single repository ceiling
- Django and Laravel storage adapters

Open an issue if you want one of these sooner, or if you have built one.

## Contributing

Pull requests are welcome. Both test suites run offline against an in-memory
GitHub, so you need neither a token nor a network connection to contribute.

```bash
cd python && python -m pytest
cd node && npm test
```

Read [CONTRIBUTING.md](CONTRIBUTING.md) for the rest.

## License

MIT. Use it, ship it, sell what you build with it. See [LICENSE](LICENSE).

## Author

Built and maintained by [Bharat CJ](https://github.com/bharatcj).

If this saved you a storage bill, a star helps the next person find it.

---

<sub>
GitHub as free file storage, GitHub as a CDN, free image hosting for developers,
S3 alternative, Cloudflare R2 alternative, Cloudinary alternative, free object
storage, GitHub Contents API upload, GitHub Git Data API batch commit, jsDelivr
CDN hosting, private repository file storage, free media storage for startups,
Python file upload backend, Node.js file upload backend, FastAPI file uploads,
Express file uploads, secure file upload validation, magic byte file type
detection, signed URL generation, self hosted media server.
</sub>
