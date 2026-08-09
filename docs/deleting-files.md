# Deleting files

Git does not forget. This surprises people at exactly the wrong moment.

## What `delete` does

```python
await store.delete("avatars/2026/08/9f3c.jpg")
```

This commits a removal. The file disappears from the branch, from listings, and
from every URL your proxy serves. Requests return 404.

The blob is still in `.git`. Anyone who can clone the repository can recover it
with `git log --diff-filter=D` and a checkout. For most applications that is
completely fine, and the version history is a feature rather than a leak, because
the repository is private and only your token can read it.

## When that is not enough

A data subject deletion request, a leaked secret, or a file that should never have
existed needs the blob gone from history too.

### Option 1: rewrite history

[`git-filter-repo`](https://github.com/newren/git-filter-repo) is the supported tool.

```bash
git clone https://github.com/OWNER/STORAGE-REPO.git
cd STORAGE-REPO
git filter-repo --invert-paths --path media/avatars/2026/08/9f3c.jpg --force
git push origin --force --all
```

Then open a support ticket asking GitHub to run garbage collection, because
unreferenced objects survive on their servers until they do.

Every clone anybody made still has the blob. Rewriting history is a repair, not a
guarantee.

### Option 2: encrypt before you store

Encrypt each file with a per object key before uploading, and keep those keys in
your database. Deleting the row destroys the key, and the blob left in git history
is noise. This is the only approach that makes deletion genuinely provable, and it
is worth the extra code when you are storing anything regulated.

### Option 3: rotate the repository

For bulk cleanup, create a fresh storage repository, copy forward only what should
survive, point the configuration at the new repository, and delete the old one.
Crude, but complete, and sometimes the fastest path.

## Pruning by age

Storage grows. A scheduled job that walks the tree and removes anything past its
useful life keeps you under the size limits:

```python
import asyncio
from datetime import datetime, timedelta, timezone

from gitstore import GitStore, GitStoreConfig

CUTOFF = datetime.now(timezone.utc) - timedelta(days=365)


async def prune():
    async with GitStore(GitStoreConfig.from_env()) as store:
        async for entry in store.walk("reports"):
            parts = entry.key.split("/")
            year, month = int(parts[2]), int(parts[3])
            if datetime(year, month, 1, tzinfo=timezone.utc) < CUTOFF:
                await store.delete(entry.key, message="prune expired report")


asyncio.run(prune())
```

The date shard in the key is what makes this cheap. No metadata lookup, no
database join, just arithmetic on the path.
