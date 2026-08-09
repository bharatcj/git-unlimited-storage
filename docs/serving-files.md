# Serving files

Storing is the easy half. How the bytes reach a browser decides whether this is a
clean architecture or an accident waiting to happen.

## Option 1: proxy through your own server

The default, and the right choice for anything private.

```mermaid
flowchart LR
    B[Browser] -->|GET /media/avatars/x.jpg| S[Your server]
    S -->|GET raw.githubusercontent.com + token| G[(Private repo)]
    G -->|bytes| S
    S -->|bytes| B
```

- The token stays on the server.
- The repository stays private and unlistable.
- URLs live on your domain, so you can move storage later without breaking links.
- You own authorization. Only your code decides who sees what.

The cost is that every byte crosses your server. Put a cache in front of it.

```python
return StreamingResponse(
    store.stream(key),
    media_type=detected_type,
    headers={
        "Cache-Control": "public, max-age=31536000, immutable",
        "ETag": f'"{info.blob_sha}"',
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    },
)
```

Because keys are opaque and never reused, `immutable` with a one year lifetime is
safe. A changed file gets a new key, so there is no cache to bust.

The blob sha makes a perfect `ETag`. It is already a content hash, so conditional
requests work correctly with no extra bookkeeping.

## Option 2: jsDelivr for public assets

If the files are genuinely public, put them in a public repository and let a real
CDN do the work:

```
https://cdn.jsdelivr.net/gh/OWNER/REPO@main/media/public/logo.png
```

- Free, global edges, no bandwidth charge to you.
- No traffic touches your server at all.
- Pin to a tag or commit sha rather than a branch to get immutable caching:
  `@v1.2.0` or `@a1b2c3d`.
- Files over 20 MB are not mirrored.

Only ever do this for assets you would be comfortable seeing on someone else's
website, because that is exactly what is possible. Anything user uploaded belongs
behind option 1.

## Option 3: signed links for private files

Sometimes a private file needs to be shareable for ten minutes: an invoice, a
download link in an email, a document handed to a third party.

```python
url = signed_path("/media", stored.key, config.signing_secret, ttl_seconds=900)
```

```
/media/media/invoices/2026/08/inv-4f2a.pdf?expires=1786000000&signature=Xk3...
```

The signature is an HMAC of the key and the expiry. Change either and it stops
verifying. There is no database lookup and no state to clean up, and the link dies
on its own.

Use short lifetimes. Fifteen minutes covers a download, and anything longer starts
behaving like a public URL that happens to be hard to guess.

## Caching layers worth adding

| Layer | Effort | Effect |
| --- | --- | --- |
| `Cache-Control: immutable` on responses | one line | browsers stop asking |
| Cloudflare in front of your domain, free plan | ten minutes | GitHub sees almost no traffic |
| Local disk or Redis cache in your proxy | an afternoon | survives CDN misses, cuts latency |
| jsDelivr for the public subset | one config flag | that traffic leaves your bill entirely |

A free Cloudflare zone in front of the proxy is the highest leverage item on this
list by a wide margin.

## Content type handling

Never echo the browser's `Content-Type` back. Derive it from the format the
library detected at upload time and store the mapping. The reference servers do
this with `EXTENSION_MEDIA_TYPES`, which only ever yields types that passed
validation.

Pair it with `nosniff` and a `sandbox` CSP so that even a file which somehow got
through cannot run script in your origin.
