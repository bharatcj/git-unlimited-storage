# Limits and quotas

Real numbers, including the ones that make this a bad idea for some workloads.

## Hard limits

| Limit | Value | What happens at the edge |
| --- | --- | --- |
| Single file | 100 MB | The API refuses the write outright |
| Single file warning | 50 MB | Accepted, GitHub warns |
| Repository size | 1 GB recommended, 5 GB is where GitHub starts caring | Nothing breaks immediately, clones get painful |
| Contents API inline read | 1 MB | Above this, read through the raw host instead |
| jsDelivr per file | 20 MB | Larger files are not mirrored |

Base64 inflates payloads by roughly 33 percent, so a 75 MB file becomes a 100 MB
request body. Keep individual uploads under about 70 MB with headroom.

## Rate limits

| Limit | Value |
| --- | --- |
| Authenticated REST requests | 5,000 per hour per token |
| Content creating requests | about 80 per minute, 500 per hour |
| Concurrent requests | 100 |

The content creation limit is the one that bites. Every upload is a write. If
your application accepts more than roughly eight uploads per second sustained,
the Contents API is the wrong tool and you will start collecting 403s.

Two mitigations are built in:

- `put_many` / `putMany` writes any number of files in a **single** commit through
  the Git Data API. A hundred file import costs one write against the limit.
- Every mutating call is serialized through an internal lock or queue, because
  GitHub rejects concurrent writes to the same repository, and retries use
  exponential backoff that honours `Retry-After`.

## Bandwidth

There is no published bandwidth quota for `raw.githubusercontent.com`, and that
is precisely the problem: an unpublished limit is one you cannot plan around.
Treat it as suitable for moderate traffic and put a cache in front of it.

For genuinely public assets, jsDelivr removes the question entirely. It is a real
CDN, it is free, and it only mirrors public repositories.

## When this is a good fit

- Profile pictures, product images, thumbnails, generated reports.
- Documents that need an audit trail, because every write is a signed commit.
- Anything under a few hundred gigabytes total.
- Side projects, internal tools, MVPs, and startups counting every rupee.
- Static assets for a public site, served from jsDelivr for free.

## When to use something else

- Video streaming, or anything needing byte range requests at scale.
- Files above 100 MB, full stop.
- Write rates above a few per second sustained.
- Storage that will pass a terabyte.
- Regulated data with a residency requirement, because you do not control where
  GitHub stores it.

Being honest about this list is what makes the rest of the approach defensible.
When you outgrow it, the interface here maps almost one to one onto S3 or R2, so
the migration is a driver swap rather than a rewrite.

## Cost comparison

At 50 GB stored and 500 GB served per month:

| Option | Monthly cost |
| --- | --- |
| GitHub private repository plus your own proxy | 0 |
| GitHub public repository plus jsDelivr | 0 |
| Cloudflare R2 | roughly 0.75 USD storage, 0 egress |
| Amazon S3 plus CloudFront | roughly 45 USD |

R2 is genuinely cheap and worth using when you have a card on file and an account
to manage. The value here is that there is nothing to sign up for, nothing to bill,
and no third party in the path that you were not already trusting with your code.
