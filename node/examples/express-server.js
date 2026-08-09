import { Readable } from 'node:stream';

import express from 'express';
import multer from 'multer';

import {
  GitStore,
  GitStoreError,
  configFromEnv,
  parseKey,
  signedPath,
  verifyKey,
} from '../src/index.js';
import { EXTENSION_MEDIA_TYPES } from '../src/validation.js';

const PUBLIC_FOLDERS = new Set(['gallery', 'avatars', 'public']);
const PRIVATE_FOLDERS = new Set(['documents', 'invoices']);
const SERVED_FOLDERS = new Set([...PUBLIC_FOLDERS, ...PRIVATE_FOLDERS]);
const UPLOAD_KEY = process.env.DEMO_UPLOAD_KEY ?? 'change-me';

const config = configFromEnv();
const store = new GitStore(config);
const app = express();
const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: config.maxBytes },
});

function requireUploadKey(req, res, next) {
  if (req.get('x-api-key') !== UPLOAD_KEY) {
    return res.status(401).json({ error: 'unauthorized', message: 'Invalid API key' });
  }
  return next();
}

function mediaTypeFor(key) {
  const ext = key.split('.').pop().toLowerCase();
  return EXTENSION_MEDIA_TYPES[ext] ?? 'application/octet-stream';
}

app.post('/uploads', requireUploadKey, upload.single('file'), async (req, res, next) => {
  try {
    const folder = req.body.folder ?? 'gallery';
    if (!SERVED_FOLDERS.has(folder)) {
      return res.status(400).json({ error: 'bad_request', message: 'Unknown folder' });
    }

    const stored = await store.put(req.file.buffer, folder, {
      filename: req.file.originalname,
      contentType: req.file.mimetype,
      kind: 'auto',
    });

    const url =
      PRIVATE_FOLDERS.has(folder) && config.signingSecret
        ? signedPath('/media', stored.key, config.signingSecret, 900, stored.publicPath)
        : `/media${stored.publicPath}`;

    return res.json({
      key: stored.key,
      size: stored.size,
      type: stored.mediaType,
      checksum: stored.checksum,
      url,
    });
  } catch (error) {
    return next(error);
  }
});

app.get('/media/*', async (req, res, next) => {
  try {
    const key = parseKey(config.normalizedRoot, req.params[0], SERVED_FOLDERS);
    const folder = key.split('/')[1] ?? '';

    if (PRIVATE_FOLDERS.has(folder)) {
      if (!config.signingSecret) {
        return res.status(403).json({ error: 'forbidden', message: 'Signing secret not set' });
      }
      verifyKey(key, config.signingSecret, req.query.signature, req.query.expires ?? 0);
    }

    const info = await store.head(key);
    if (!info) return res.status(404).json({ error: 'not_found', message: 'Media not found' });

    res.set({
      'Content-Type': mediaTypeFor(key),
      'Content-Length': String(info.size),
      ETag: `"${info.blobSha}"`,
      'Cache-Control': PUBLIC_FOLDERS.has(folder)
        ? 'public, max-age=31536000, immutable'
        : 'private, no-store',
      'X-Content-Type-Options': 'nosniff',
      'Content-Security-Policy': "default-src 'none'; sandbox",
    });

    const body = await store.stream(key);
    return Readable.fromWeb(body).pipe(res);
  } catch (error) {
    return next(error);
  }
});

app.delete('/media/*', requireUploadKey, async (req, res, next) => {
  try {
    const key = parseKey(config.normalizedRoot, req.params[0], SERVED_FOLDERS);
    const removed = await store.delete(key);
    if (!removed) return res.status(404).json({ error: 'not_found', message: 'Media not found' });
    return res.json({ deleted: key });
  } catch (error) {
    return next(error);
  }
});

app.get('/health', async (_req, res, next) => {
  try {
    const usage = await store.usage();
    return res.json({
      repo: usage.repo,
      private: usage.private,
      megabytes: Number((usage.sizeBytes / 1024 / 1024).toFixed(2)),
    });
  } catch (error) {
    return next(error);
  }
});

app.use((error, _req, res, _next) => {
  if (error instanceof GitStoreError) {
    return res.status(error.statusCode).json({ error: error.code, message: error.message });
  }
  return res.status(500).json({ error: 'internal_error', message: 'Something went wrong' });
});

const port = Number(process.env.PORT ?? 3000);

store.assertPrivate().then(() => {
  app.listen(port, () => {
    process.stdout.write(`gitstore media service listening on http://localhost:${port}\n`);
  });
});
