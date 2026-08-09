import assert from 'node:assert/strict';
import { test } from 'node:test';

import { signKey, signedPath, verifyKey } from '../src/signing.js';
import { ValidationError } from '../src/errors.js';

const SECRET = 'a-long-random-secret-value';

test('sign and verify round trip', () => {
  const { signature, expires } = signKey('media/kyc/a.pdf', SECRET, 60);
  verifyKey('media/kyc/a.pdf', SECRET, signature, expires);
});

test('expired links are rejected', () => {
  const past = Math.floor(Date.now() / 1000) - 120;
  const { signature, expires } = signKey('media/kyc/a.pdf', SECRET, 1, past);
  assert.throws(() => verifyKey('media/kyc/a.pdf', SECRET, signature, expires), ValidationError);
});

test('signature is bound to the key', () => {
  const { signature, expires } = signKey('media/kyc/a.pdf', SECRET, 60);
  assert.throws(() => verifyKey('media/kyc/b.pdf', SECRET, signature, expires), ValidationError);
});

test('tampered signatures are rejected', () => {
  const { expires } = signKey('media/kyc/a.pdf', SECRET, 60);
  assert.throws(() => verifyKey('media/kyc/a.pdf', SECRET, 'forged', expires), ValidationError);
});

test('signedPath carries the query parameters', () => {
  const path = signedPath('/media', 'media/kyc/a.pdf', SECRET, 60);
  assert.ok(path.startsWith('/media/media/kyc/a.pdf?expires='));
  assert.ok(path.includes('signature='));
});
