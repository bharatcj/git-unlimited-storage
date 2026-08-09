# gitstore for Node.js

A dependency free ES module that turns a **private** GitHub repository into a file storage backend.

Requires Node 18 or newer. It uses the built-in `fetch`, `node:crypto` and nothing else.

## Install

Copy the `node/src` folder into your project, or install straight from GitHub:

```bash
npm install github:bharatcj/git-unlimited-storage#main
```

## Configure

```bash
export GITSTORE_TOKEN=github_pat_your_fine_grained_token
export GITSTORE_REPO=your-username/your-private-storage
export GITSTORE_BRANCH=main
export GITSTORE_ROOT=media
export GITSTORE_MAX_BYTES=26214400
export GITSTORE_SIGNING_SECRET=a-long-random-string
```

Every variable except `GITSTORE_TOKEN` and `GITSTORE_REPO` has a sane default. The full list lives in [docs/configuration.md](../docs/configuration.md).

## Upload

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
console.log(stored.checksum);
console.log(stored.publicPath);
```

`put` reads the real magic bytes of the payload. A `.jpg` that is actually a PHP
script is rejected before it ever reaches the repository.

## Upload many files in one commit

```js
const stored = await store.putMany(
  [
    { data: firstBuffer, folder: 'gallery', filename: 'one.jpg' },
    { data: secondBuffer, folder: 'gallery', filename: 'two.png' },
    { data: pdfBuffer, folder: 'documents', kind: 'document' },
  ],
  { message: 'import gallery batch' },
);
```

`putMany` goes through the Git Data API: blobs, one tree, one commit, one ref
update. Fifty files cost one commit instead of fifty.

## Read

```js
const buffer = await store.get('avatars/2026/08/9f3c.jpg');

const webStream = await store.stream('documents/2026/08/contract.pdf');

const info = await store.head('avatars/2026/08/9f3c.jpg');
const entries = await store.list('gallery');
const everything = await store.walk('gallery');
```

`stream` hands back a Web `ReadableStream`. In Express, pipe it with
`Readable.fromWeb(stream).pipe(res)`.

## Delete

```js
await store.delete('avatars/2026/08/9f3c.jpg');
```

The blob leaves the working tree but stays in history. See
[docs/deleting-files.md](../docs/deleting-files.md) if you need it gone permanently.

## Concurrency

Every mutating call goes through an internal queue, because GitHub rejects
concurrent writes to the same repository with a 409. Reads are never queued.
Retries use exponential backoff and honour `Retry-After`.

## Command line

```bash
node bin/gitstore.js doctor
node bin/gitstore.js put photo.jpg receipt.pdf --folder gallery
node bin/gitstore.js ls gallery --recursive
node bin/gitstore.js url gallery/2026/08/9f3c.jpg
node bin/gitstore.js rm gallery/2026/08/9f3c.jpg
```

`doctor` exits non-zero when the storage repository is public, which makes it a
useful pre-deploy check in CI.

## Serve files

```bash
npm install express multer
node examples/express-server.js
```

The reference service exposes upload, delete, a streaming proxy that keeps the
token server side, and signed time-limited links for private folders.

## Errors

Every failure is a `GitStoreError` subclass carrying `statusCode` and `code`:

| Error | Status | When |
| --- | --- | --- |
| `ValidationError` | 400 | bad signature, wrong folder, traversal attempt |
| `ObjectNotFound` | 404 | key is not in the repository |
| `PayloadTooLarge` | 413 | file exceeds `maxBytes` |
| `ConflictError` | 409 | branch moved during a write |
| `RateLimited` | 429 | GitHub throttled the token |
| `UpstreamError` | 502 | GitHub unreachable or refused the request |
| `ConfigError` | 500 | missing or malformed configuration |

## Tests

```bash
npm test
```

Thirty nine tests run against an in-memory GitHub built on a `fetch` stub, so the
suite needs no token and no network.
