# Frequently asked questions

## Is using GitHub as a file storage backend allowed?

GitHub's Acceptable Use Policies ask that repositories be used for software
development and the things that support it: assets, documentation, releases,
data your project needs. Storing your application's images and documents in a
private repository fits that. Using GitHub as a general purpose file locker,
a media hosting service for unrelated content, or a backup target for your movie
collection does not, and accounts do get suspended for it.

The honest summary: keep it project related, keep it reasonable in size, and you
are doing what plenty of production applications already do.

## Does the storage repository have to be private?

Yes, unless the files are genuinely public assets like a logo. A public
repository is world readable, crawlable and forkable. Every user upload placed in
one is permanently exposed, and flipping the repository to private afterwards does
not recall the copies that already exist.

This library refuses to start against a public repository unless you explicitly
set `public_repo`. That interlock exists because the mistake is one way.

## Is GitHub storage really unlimited?

No, and anyone claiming otherwise is selling something. Individual files stop at
100 MB. GitHub recommends repositories stay under 1 GB and starts paying attention
around 5 GB. What is unlimited is the number of repositories, so the practical
ceiling is a few hundred gigabytes spread across several, at which point you have
outgrown the idea. See [limits-and-quotas.md](limits-and-quotas.md).

## How is this different from Git LFS?

Git LFS is a paid product with its own storage and bandwidth quotas, designed for
large files inside a repository you clone. This stores files through the API and
never clones anything, so LFS quotas never enter the picture. Different tool,
different problem.

## Will thousands of commits slow the repository down?

Commit count is cheap. What hurts is thousands of entries in a single directory,
because git reads trees whole. That is exactly why keys are sharded by year and
month. Leave `shard_by_date` on and a repository with a hundred thousand objects
behaves fine.

## What happens when I hit the rate limit?

The client retries with exponential backoff and honours `Retry-After`. If the
limit is still exceeded you get a `RateLimited` error carrying `retry_after`, and
your application decides whether to queue the upload or fail the request. For
bulk work, `put_many` writes any number of files as one request against the write
limit.

## Can I serve files directly from GitHub instead of proxying?

For public repositories, yes, and jsDelivr is the right way to do it: real CDN,
free, no bandwidth cost. For private repositories, no. Serving directly would
require putting the token in the browser, which hands every visitor write access
to your storage.

## How do I migrate to S3 or R2 later?

Swap the driver. The interface here is deliberately the same shape as an object
store: `put`, `get`, `head`, `delete`, `list`. Keep serving through your own
`/media/...` route from day one and the migration never touches a single stored
URL, because the URLs were always yours.

## Does this work with GitHub Enterprise Server?

Yes. Point `GITSTORE_API_BASE` and `GITSTORE_RAW_BASE` at your instance. Nothing
else changes.

## Can I use it from a mobile app or the browser directly?

No. The token must stay on a server. Upload through your own authenticated
endpoint, which is what the reference servers demonstrate. A token shipped in an
app binary is a token in the hands of anyone who unzips the app.

## Why not just pay for R2, it is cheap?

Often you should, and the docs say so plainly. This exists for the cases where a
card on file is the actual obstacle: student projects, side projects, internal
tools, early stage products in markets where cloud billing is genuinely painful,
and any situation where one fewer vendor in the stack is worth something. You are
already trusting GitHub with your source code.

## Can files be recovered after deletion?

Yes, from git history, which is usually a feature. If you need a file genuinely
destroyed, read [deleting-files.md](deleting-files.md), because a plain delete
will not do it.

## Does it handle concurrent uploads?

Yes. GitHub rejects concurrent writes to the same repository, so every mutating
call passes through a lock in Python and a promise queue in Node. Reads are never
serialized.

## What file types are accepted?

JPEG, PNG, WebP, GIF, BMP, TIFF, AVIF and HEIC as images. PDF as a document. MP3,
WAV and OGG as audio. MP4 and WebM as video. ZIP as an archive. Anything at all
with `kind="binary"`. SVG is refused on purpose, because it executes script.

Every check is on magic bytes, not on the file extension or the declared content
type, both of which are attacker controlled.
