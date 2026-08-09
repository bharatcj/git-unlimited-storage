import { PayloadTooLarge, ValidationError } from './errors.js';

export const IMAGE = 'image';
export const DOCUMENT = 'document';
export const AUDIO = 'audio';
export const VIDEO = 'video';
export const ARCHIVE = 'archive';
export const BINARY = 'binary';

export const BLOCKED_CONTENT_TYPES = new Set([
  'application/javascript',
  'application/php',
  'application/svg+xml',
  'application/x-httpd-php',
  'application/x-msdownload',
  'application/x-sh',
  'application/xhtml+xml',
  'application/xml',
  'image/svg+xml',
  'text/html',
  'text/javascript',
  'text/php',
  'text/xml',
]);

const ACTIVE_CONTENT_MARKERS = ['<?php', '<script', '<svg', '<!doctype html', '<html', '<%@'];

export const EXTENSION_MEDIA_TYPES = {
  avif: 'image/avif',
  bmp: 'image/bmp',
  gif: 'image/gif',
  heic: 'image/heic',
  jpg: 'image/jpeg',
  png: 'image/png',
  tif: 'image/tiff',
  webp: 'image/webp',
  pdf: 'application/pdf',
  mp3: 'audio/mpeg',
  ogg: 'audio/ogg',
  wav: 'audio/wav',
  mp4: 'video/mp4',
  webm: 'video/webm',
  zip: 'application/zip',
  bin: 'application/octet-stream',
};

export const KIND_EXTENSIONS = {
  [IMAGE]: new Set(['avif', 'bmp', 'gif', 'heic', 'jpg', 'png', 'tif', 'webp']),
  [DOCUMENT]: new Set(['pdf']),
  [AUDIO]: new Set(['mp3', 'ogg', 'wav']),
  [VIDEO]: new Set(['mp4', 'webm']),
  [ARCHIVE]: new Set(['zip']),
  [BINARY]: new Set(Object.keys(EXTENSION_MEDIA_TYPES)),
};

const MIN_MEANINGFUL_BYTES = 32;

function startsWith(buffer, bytes, offset = 0) {
  if (buffer.length < offset + bytes.length) return false;
  for (let i = 0; i < bytes.length; i += 1) {
    if (buffer[offset + i] !== bytes[i]) return false;
  }
  return true;
}

function ascii(buffer, start, end) {
  return Buffer.from(buffer.subarray(start, end)).toString('latin1');
}

function detected(ext, mediaType, kind) {
  return { ext, mediaType, kind };
}

function ftypBrand(buffer) {
  if (buffer.length < 12) return null;
  if (ascii(buffer, 4, 8) !== 'ftyp') return null;
  return ascii(buffer, 8, 12).toLowerCase();
}

export function sniff(input) {
  const buffer = Buffer.isBuffer(input) ? input : Buffer.from(input);
  if (buffer.length < 4) return null;

  if (startsWith(buffer, [0xff, 0xd8, 0xff])) return detected('jpg', 'image/jpeg', IMAGE);
  if (startsWith(buffer, [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])) {
    return detected('png', 'image/png', IMAGE);
  }
  const head6 = ascii(buffer, 0, 6);
  if (head6 === 'GIF87a' || head6 === 'GIF89a') return detected('gif', 'image/gif', IMAGE);
  if (ascii(buffer, 0, 2) === 'BM') return detected('bmp', 'image/bmp', IMAGE);
  if (startsWith(buffer, [0x49, 0x49, 0x2a, 0x00]) || startsWith(buffer, [0x4d, 0x4d, 0x00, 0x2a])) {
    return detected('tif', 'image/tiff', IMAGE);
  }
  if (ascii(buffer, 0, 4) === 'RIFF' && buffer.length >= 12) {
    const container = ascii(buffer, 8, 12);
    if (container === 'WEBP') return detected('webp', 'image/webp', IMAGE);
    if (container === 'WAVE') return detected('wav', 'audio/wav', AUDIO);
  }
  const brand = ftypBrand(buffer);
  if (brand) {
    if (brand.startsWith('avif') || brand.startsWith('avis')) {
      return detected('avif', 'image/avif', IMAGE);
    }
    if (brand.startsWith('heic') || brand.startsWith('heix') || brand.startsWith('mif1')) {
      return detected('heic', 'image/heic', IMAGE);
    }
    return detected('mp4', 'video/mp4', VIDEO);
  }
  if (ascii(buffer, 0, 5) === '%PDF-') return detected('pdf', 'application/pdf', DOCUMENT);
  if (ascii(buffer, 0, 3) === 'ID3' || (buffer[0] === 0xff && (buffer[1] & 0xe0) === 0xe0)) {
    return detected('mp3', 'audio/mpeg', AUDIO);
  }
  if (ascii(buffer, 0, 4) === 'OggS') return detected('ogg', 'audio/ogg', AUDIO);
  if (startsWith(buffer, [0x1a, 0x45, 0xdf, 0xa3])) return detected('webm', 'video/webm', VIDEO);
  if (ascii(buffer, 0, 2) === 'PK') return detected('zip', 'application/zip', ARCHIVE);
  return null;
}

export function carriesActiveContent(buffer, window = 8192) {
  const head = Buffer.from(buffer.subarray(0, window)).toString('latin1').toLowerCase();
  return ACTIVE_CONTENT_MARKERS.some((marker) => head.includes(marker));
}

export function normalizeContentType(declared) {
  return String(declared ?? '').split(';')[0].trim().toLowerCase();
}

export function inspect(input, { declaredContentType = null, kind = IMAGE, maxBytes = null } = {}) {
  const buffer = Buffer.isBuffer(input) ? input : Buffer.from(input);

  if (buffer.length === 0) throw new ValidationError('The uploaded file is empty');
  if (maxBytes !== null && buffer.length > maxBytes) {
    throw new PayloadTooLarge('The uploaded file is larger than the configured limit', {
      detail: `${buffer.length} bytes > ${maxBytes} bytes`,
    });
  }
  if (buffer.length < MIN_MEANINGFUL_BYTES) {
    throw new ValidationError('The uploaded file is too small to be a valid asset');
  }

  const declared = normalizeContentType(declaredContentType);
  if (BLOCKED_CONTENT_TYPES.has(declared)) {
    throw new ValidationError('This content type is not accepted');
  }

  const found = sniff(buffer);
  if (!found) {
    if (kind === BINARY) return detected('bin', 'application/octet-stream', BINARY);
    throw new ValidationError('The file signature did not match any accepted format');
  }

  const allowed = KIND_EXTENSIONS[kind];
  if (!allowed) throw new ValidationError(`Unknown validation kind ${kind}`);
  if (!allowed.has(found.ext)) {
    throw new ValidationError(`A ${kind} was expected but the file is ${found.mediaType}`);
  }

  if (declared && declared !== 'application/octet-stream' && declared !== found.mediaType) {
    throw new ValidationError('The file contents do not match the declared content type');
  }

  if ((found.kind === IMAGE || found.kind === DOCUMENT) && carriesActiveContent(buffer)) {
    throw new ValidationError('The file embeds markup or script content and was rejected');
  }

  return found;
}

export function inspectAuto(input, { declaredContentType = null, kinds = [IMAGE, DOCUMENT], maxBytes = null } = {}) {
  let last = null;
  for (const kind of kinds) {
    try {
      return inspect(input, { declaredContentType, kind, maxBytes });
    } catch (error) {
      if (!(error instanceof ValidationError)) throw error;
      last = error;
    }
  }
  throw last ?? new ValidationError('No accepted format matched');
}
