# How it works

A GitHub repository is a content addressed object database with an HTTP API in
front of it. That is most of what an object store is. This project treats it as one.

## The three moving parts

```mermaid
flowchart LR
    A[Your app] -->|1. validate bytes| B[gitstore]
    B -->|2. PUT contents API| C[(Private GitHub repo)]
    D[Browser] -->|3. GET /media/key| A
    A -->|4. stream with token| C
```

1. Your application hands raw bytes to the library.
2. The library checks the bytes, picks a key, and commits the file to a private repository.
3. Browsers ask **your** server for the file, never GitHub.
4. Your server streams it back from `raw.githubusercontent.com` using the token that only it holds.

The token never leaves your backend. The repository stays private. Visitors see
your domain, and can never enumerate your storage.

## Writing a file

GitHub's Contents API accepts base64 in a single request:

```http
PUT /repos/OWNER/REPO/contents/media/avatars/2026/08/9f3c.jpg
Authorization: Bearer <token>

{
  "message": "store avatars/2026/08/9f3c.jpg",
  "content": "<base64 bytes>",
  "branch": "main"
}
```

One request, one commit, one file. Updating an existing path requires the blob
`sha` of the current version, which is why `put` looks the object up first.

## Writing many files

One commit per file is wasteful and burns the write rate limit. For batches the
library drops to the Git Data API and builds the commit by hand:

```mermaid
sequenceDiagram
    participant App
    participant GitHub
    App->>GitHub: GET git/ref/heads/main
    GitHub-->>App: base commit sha
    App->>GitHub: GET git/commits/{sha}
    GitHub-->>App: base tree sha
    loop every file
        App->>GitHub: POST git/blobs
        GitHub-->>App: blob sha
    end
    App->>GitHub: POST git/trees (base_tree + entries)
    GitHub-->>App: tree sha
    App->>GitHub: POST git/commits
    GitHub-->>App: commit sha
    App->>GitHub: PATCH git/refs/heads/main
```

Fifty files become one commit. The history stays readable and the rate limit
barely moves.

## Reading a file

Two paths exist and they solve different problems.

**Private repository, your own proxy.** Your server requests
`https://raw.githubusercontent.com/OWNER/REPO/main/media/...` with the token
attached, and streams the response through to the browser. The file is private
until your code decides otherwise. This is the default and the one worth using.

**Public repository, jsDelivr.** For assets that are genuinely public, jsDelivr
mirrors any public GitHub repo at `https://cdn.jsdelivr.net/gh/OWNER/REPO@ref/path`
with real CDN edges and no rate limit worth worrying about. Zero bandwidth cost
to you. It only works for public repositories, so nothing sensitive can live there.

## Key layout

```
media/                  root, configurable
  avatars/              folder, one per logical bucket
    2026/08/            date shard
      9f3c2a1b.jpg      opaque name
```

The date shard matters. Git trees are read whole, so ten thousand files in one
directory make every listing and every commit slower. Sharding by year and month
keeps directories small forever.

Names are opaque by default. If a filename is supplied it is slugified and a
random suffix is appended, so `Invoice Jan 2026.pdf` becomes
`invoice-jan-2026-4f2ac91b0d3e.pdf`. Nothing user controlled ever reaches the path
verbatim.

Set `content_addressed` and the name becomes the SHA-256 of the bytes instead.
Uploading the same file twice then costs one commit rather than two.

## Versioning comes free

Every write is a commit. `git log` over the storage repository is a complete,
tamper evident audit trail of every file that has ever existed, who wrote it, and
when. Recovering a file someone deleted last Tuesday is `git checkout`, not a
support ticket. No object store gives you that without extra configuration and
extra cost.
