import { createHmac, timingSafeEqual } from 'node:crypto';

import { ConfigError, ValidationError } from './errors.js';

function signature(secret, key, expires) {
  return createHmac('sha256', secret).update(`${key}:${expires}`).digest('base64url');
}

export function signKey(key, secret, ttlSeconds = 900, now = null) {
  if (!secret) throw new ConfigError('A signing secret is required to sign object keys');
  if (ttlSeconds <= 0) throw new ConfigError('ttlSeconds must be positive');
  const base = now ?? Math.floor(Date.now() / 1000);
  const expires = base + ttlSeconds;
  return { signature: signature(secret, key, expires), expires };
}

export function signedPath(basePath, key, secret, ttlSeconds = 900, path = null) {
  const signed = signKey(key, secret, ttlSeconds);
  const prefix = String(basePath).replace(/\/+$/, '');
  const tail = String(path ?? key).replace(/^\/+/, '');
  return `${prefix}/${tail}?expires=${signed.expires}&signature=${signed.signature}`;
}

export function verifyKey(key, secret, provided, expires, now = null) {
  if (!secret) throw new ConfigError('A signing secret is required to verify object keys');

  const expiry = Number.parseInt(expires, 10);
  if (Number.isNaN(expiry)) throw new ValidationError('The link expiry is malformed');

  const current = now ?? Math.floor(Date.now() / 1000);
  if (expiry < current) throw new ValidationError('This link has expired');

  const expected = Buffer.from(signature(secret, key, expiry));
  const actual = Buffer.from(String(provided ?? ''));
  if (expected.length !== actual.length || !timingSafeEqual(expected, actual)) {
    throw new ValidationError('This link signature is not valid');
  }
}
