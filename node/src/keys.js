import { createHash, randomUUID } from 'node:crypto';

import { ValidationError } from './errors.js';

const SAFE_SEGMENT = /^[a-z0-9][a-z0-9._-]{0,63}$/;
const UNSAFE_CHARS = /[^a-zA-Z0-9._-]+/g;
const RESERVED_SEGMENTS = new Set(['.git', '.github', '.', '..']);

export function slugify(value, fallback = 'file') {
  const cleaned = String(value)
    .trim()
    .toLowerCase()
    .replace(UNSAFE_CHARS, '-')
    .replace(/^[-._]+|[-._]+$/g, '')
    .replace(/-{2,}/g, '-');
  return cleaned.slice(0, 64) || fallback;
}

export function rejectTraversal(raw) {
  const segments = String(raw).replace(/\\/g, '/').split('/');
  if (segments.some((segment) => segment === '.' || segment === '..')) {
    throw new ValidationError('Path traversal is not allowed');
  }
  return segments.filter(Boolean);
}

export function normalizeFolder(folder) {
  const parts = rejectTraversal(folder);
  if (parts.length === 0) throw new ValidationError('A folder name is required');
  return parts
    .map((part) => {
      const slug = slugify(part, '');
      if (!slug || RESERVED_SEGMENTS.has(slug) || !SAFE_SEGMENT.test(slug)) {
        throw new ValidationError(`Folder segment ${part} is not allowed`);
      }
      return slug;
    })
    .join('/');
}

export function dateShard(moment = new Date()) {
  const year = String(moment.getUTCFullYear()).padStart(4, '0');
  const month = String(moment.getUTCMonth() + 1).padStart(2, '0');
  return `${year}/${month}`;
}

export function digest(buffer) {
  return createHash('sha256').update(buffer).digest('hex');
}

export function buildKey(root, folder, ext, options = {}) {
  const {
    raw = null,
    filename = null,
    shardByDate = true,
    contentAddressed = false,
    moment = new Date(),
  } = options;

  const segments = [];
  const rootClean = String(root).replace(/^\/+|\/+$/g, '');
  if (rootClean) segments.push(rootClean);
  segments.push(normalizeFolder(folder));
  if (shardByDate) segments.push(dateShard(moment));

  let stem;
  if (contentAddressed) {
    if (!raw) throw new ValidationError('Content addressed keys require the file bytes');
    stem = digest(raw).slice(0, 40);
  } else if (filename) {
    const base = String(filename).split('/').pop().replace(/\.[^.]*$/, '');
    stem = `${slugify(base)}-${randomUUID().replace(/-/g, '').slice(0, 12)}`;
  } else {
    stem = randomUUID().replace(/-/g, '');
  }

  segments.push(`${stem}.${String(ext).toLowerCase().replace(/^\.+/, '')}`);
  return segments.join('/');
}

export function parseKey(root, candidate, allowedFolders = null) {
  if (!candidate) throw new ValidationError('An object key is required');

  const unquoted = String(candidate).split('?')[0].split('#')[0];
  let parts = rejectTraversal(unquoted);
  if (parts.length === 0) throw new ValidationError('An object key is required');

  const rootClean = String(root).replace(/^\/+|\/+$/g, '');
  if (rootClean) {
    const rootParts = rootClean.split('/');
    while (
      parts.length >= rootParts.length &&
      rootParts.every((part, index) => parts[index] === part)
    ) {
      parts = parts.slice(rootParts.length);
    }
    if (parts.length === 0) throw new ValidationError('An object key is required');
  }

  for (const part of parts) {
    if (RESERVED_SEGMENTS.has(part) || part.startsWith('-')) {
      throw new ValidationError('That object key is not allowed');
    }
    if (!SAFE_SEGMENT.test(part.toLowerCase())) {
      throw new ValidationError('That object key is not allowed');
    }
  }

  if (allowedFolders && !allowedFolders.has(parts[0])) {
    throw new ValidationError('That folder is not served');
  }

  const rebuilt = parts.join('/');
  return rootClean ? `${rootClean}/${rebuilt}` : rebuilt;
}

export function stripRoot(root, key) {
  const rootClean = String(root).replace(/^\/+|\/+$/g, '');
  if (rootClean && key.startsWith(`${rootClean}/`)) return key.slice(rootClean.length + 1);
  return key;
}
