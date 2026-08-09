# Setup

Ten minutes, start to finish. The only thing you must not get wrong is step 1.

## 1. Create the storage repository and make it private

Go to [github.com/new](https://github.com/new).

- **Name**: something obvious, `my-app-storage` works.
- **Visibility**: **Private**. Not public. Not "I will change it later".
- **Initialize with a README**: yes. The repository needs at least one commit
  before the API will accept writes to a branch.

Keep this repository separate from your application code. It will accumulate
thousands of binary commits and you do not want that in the repository you
actually develop in.

> If you skip the private setting, every file you ever upload is world readable
> and indexable by search engines. There is no undo for that. Files already
> pushed to a public repository must be treated as leaked even after you flip the
> switch, because forks, caches and crawlers keep copies.

Verify it before you write a single line:

```bash
python -m gitstore doctor
```

```bash
node bin/gitstore.js doctor
```

Both print `private : True` and exit non-zero if they do not. Put that command in
your CI pipeline.

## 2. Create a fine grained token

Go to **Settings → Developer settings → Personal access tokens → Fine-grained tokens**,
then **Generate new token**.

- **Resource owner**: your account.
- **Repository access**: **Only select repositories**, and pick the storage
  repository alone. Never "All repositories".
- **Permissions**: **Contents: Read and write**. Nothing else. Metadata read is
  added automatically and is required.
- **Expiration**: as short as you can operate with. Ninety days is a reasonable
  compromise, and rotating it is a two minute job.

Classic tokens work too, but the `repo` scope grants access to every repository
you own, which is exactly what you do not want for a token sitting in a web
server's environment.

## 3. Wire up the environment

```bash
GITSTORE_TOKEN=github_pat_your_token
GITSTORE_REPO=your-username/my-app-storage
GITSTORE_BRANCH=main
GITSTORE_ROOT=media
GITSTORE_MAX_BYTES=26214400
GITSTORE_SIGNING_SECRET=generate-a-long-random-string
```

Generate the signing secret with something that is actually random:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

```bash
node -e "console.log(require('crypto').randomBytes(48).toString('base64url'))"
```

The `.env` file belongs in `.gitignore`. Always. See
[security-checklist.md](security-checklist.md) for the rest.

## 4. Upload something

```bash
python -m gitstore put photo.jpg --folder gallery
```

```bash
node bin/gitstore.js put photo.jpg --folder gallery
```

You should see a key like `media/gallery/2026/08/photo-4f2ac91b0d3e.jpg`, and a
matching commit in the repository's history.

## 5. Serve it

Run one of the reference servers:

```bash
cd python && uvicorn examples.fastapi_server:app --reload
```

```bash
cd node && node examples/express-server.js
```

Then open `http://localhost:8000/media/gallery/2026/08/photo-4f2ac91b0d3e.jpg`.
The browser talks only to your server, and your server holds the token. Read
[serving-files.md](serving-files.md) for caching, CDN and signed link options.

## 6. Decide what happens at scale

Before you put this in front of real traffic, read
[limits-and-quotas.md](limits-and-quotas.md). The approach is genuinely good for
a large class of applications and genuinely wrong for a few. Knowing which one you
are takes five minutes and saves a migration.
