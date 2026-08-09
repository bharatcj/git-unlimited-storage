import assert from 'node:assert/strict';
import { test } from 'node:test';

import { buildKey, parseKey, slugify, stripRoot } from '../src/keys.js';
import { ValidationError } from '../src/errors.js';

test('slugify strips unsafe characters', () => {
  assert.equal(slugify('My Photo (2024)!.png'), 'my-photo-2024-.png');
});

test('buildKey uses root and folder', () => {
  const key = buildKey('media', 'avatars', 'png', { shardByDate: false });
  assert.ok(key.startsWith('media/avatars/'));
  assert.ok(key.endsWith('.png'));
});

test('buildKey shards by date', () => {
  const key = buildKey('media', 'gallery', 'jpg', { shardByDate: true });
  const parts = key.split('/');
  assert.equal(parts[0], 'media');
  assert.equal(parts[1], 'gallery');
  assert.equal(parts.length, 5);
});

test('content addressed keys are stable', () => {
  const options = { raw: Buffer.from('same bytes'), contentAddressed: true, shardByDate: false };
  assert.equal(
    buildKey('media', 'docs', 'pdf', options),
    buildKey('media', 'docs', 'pdf', options),
  );
});

test('buildKey rejects traversal folders', () => {
  assert.throws(() => buildKey('media', '../../etc', 'png'), ValidationError);
});

test('parseKey prefixes the root exactly once', () => {
  assert.equal(parseKey('media', 'avatars/a.png'), 'media/avatars/a.png');
  assert.equal(parseKey('media', 'media/avatars/a.png'), 'media/avatars/a.png');
  assert.equal(parseKey('media', 'media/media/avatars/a.png'), 'media/avatars/a.png');
});

test('parseKey blocks traversal', () => {
  assert.throws(() => parseKey('media', '../../.git/config'), ValidationError);
});

test('parseKey enforces allowed folders', () => {
  assert.throws(() => parseKey('media', 'secrets/a.png', new Set(['avatars'])), ValidationError);
  assert.equal(parseKey('media', 'avatars/a.png', new Set(['avatars'])), 'media/avatars/a.png');
});

test('stripRoot removes the configured prefix', () => {
  assert.equal(stripRoot('media', 'media/avatars/a.png'), 'avatars/a.png');
  assert.equal(stripRoot('media', 'avatars/a.png'), 'avatars/a.png');
});
