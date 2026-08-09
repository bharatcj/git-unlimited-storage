# Configuration

Everything is read from the environment with the `GITSTORE_` prefix, or passed
directly to `GitStoreConfig` in Python and `createConfig` in Node.

| Variable | Default | Meaning |
| --- | --- | --- |
| `GITSTORE_TOKEN` | required | Fine grained token with Contents read and write |
| `GITSTORE_REPO` | required | `owner/name` of the private storage repository |
| `GITSTORE_BRANCH` | `main` | Branch that holds the objects |
| `GITSTORE_ROOT` | `media` | Top level folder inside the repository |
| `GITSTORE_MAX_BYTES` | `26214400` | Largest accepted upload, 25 MB |
| `GITSTORE_TIMEOUT` | `30` seconds, `30000` ms in Node | Per request timeout |
| `GITSTORE_RETRIES` | `3` | Retries on throttling, conflicts and network errors |
| `GITSTORE_COMMITTER_NAME` | `gitstore` | Name recorded on each commit |
| `GITSTORE_COMMITTER_EMAIL` | `gitstore@users.noreply.github.com` | Email recorded on each commit |
| `GITSTORE_PUBLIC_REPO` | `false` | Set true only when the repository is deliberately public |
| `GITSTORE_SHARD_BY_DATE` | `true` | Insert `YYYY/MM` into keys |
| `GITSTORE_CONTENT_ADDRESSED` | `false` | Name objects by SHA-256 and deduplicate |
| `GITSTORE_SIGNING_SECRET` | empty | HMAC secret for time limited links |
| `GITSTORE_API_BASE` | `https://api.github.com` | Change for GitHub Enterprise Server |
| `GITSTORE_RAW_BASE` | `https://raw.githubusercontent.com` | Change for GitHub Enterprise Server |
| `GITSTORE_CDN_BASE` | `https://cdn.jsdelivr.net/gh` | Change to self host a mirror |

`GITHUB_TOKEN` is accepted as a fallback for `GITSTORE_TOKEN`, which makes the
library work inside GitHub Actions without extra wiring.

## In code

```python
from gitstore import GitStore, GitStoreConfig

config = GitStoreConfig(
    token=os.environ["GITSTORE_TOKEN"],
    repo="acme/acme-storage",
    root="uploads",
    max_bytes=10 * 1024 * 1024,
    content_addressed=True,
)

store = GitStore(config)
```

```js
import { GitStore, createConfig } from 'gitstore';

const config = createConfig({
  token: process.env.GITSTORE_TOKEN,
  repo: 'acme/acme-storage',
  root: 'uploads',
  maxBytes: 10 * 1024 * 1024,
  contentAddressed: true,
});

const store = new GitStore(config);
```

`GitStoreConfig.from_env()` and `configFromEnv()` read the table above.
`config.with_overrides(...)` in Python returns a modified copy, which is useful
when one process writes to several repositories.

## Notes on individual settings

**`root`** namespaces the objects so the repository can also hold a README, a
license and a pruning workflow without them colliding with storage.

**`max_bytes`** is enforced before any network call. Set it to what your process
can hold in memory, since uploads are buffered. It cannot exceed 100 MB, the
GitHub blob ceiling.

**`content_addressed`** turns the store into a deduplicating one. Identical bytes
produce an identical key, so re-uploading costs nothing and the same avatar shared
by a thousand users is stored once. The tradeoff is that you cannot tell two
logical objects apart if their bytes match, and deleting one deletes both.

**`shard_by_date`** should stay on. Directories with tens of thousands of entries
make every tree operation slower, and there is no way to reorganize later without
rewriting keys.

**`public_repo`** is a safety interlock, not a feature. `assert_private` throws
unless the repository is private or this flag is explicitly set, so the only way
to serve from a public repository is to say so out loud in configuration.

**`retries`** covers 429, 409, 422 and 5xx responses with exponential backoff and
respects `Retry-After`. Set it to 0 in tests.
