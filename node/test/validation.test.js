import assert from 'node:assert/strict';
import { test } from 'node:test';

import { DOCUMENT, IMAGE, inspect, sniff } from '../src/validation.js';
import { PayloadTooLarge, ValidationError } from '../src/errors.js';
import { JPEG_STUB, PDF_STUB, PNG_1PX, SVG_STUB } from '../fixtures/fake-github.js';

test('sniff detects png', () => {
  const found = sniff(PNG_1PX);
  assert.equal(found.ext, 'png');
  assert.equal(found.mediaType, 'image/png');
  assert.equal(found.kind, IMAGE);
});

test('sniff detects jpeg', () => {
  assert.equal(sniff(JPEG_STUB).ext, 'jpg');
});

test('sniff detects pdf', () => {
  const found = sniff(PDF_STUB);
  assert.equal(found.ext, 'pdf');
  assert.equal(found.kind, DOCUMENT);
});

test('sniff returns null for plain text', () => {
  assert.equal(sniff(Buffer.from('not a real file at all, just text')), null);
});

test('inspect accepts a matching declaration', () => {
  const found = inspect(PNG_1PX, { declaredContentType: 'image/png', kind: IMAGE });
  assert.equal(found.ext, 'png');
});

test('inspect rejects a mismatched declaration', () => {
  assert.throws(
    () => inspect(PNG_1PX, { declaredContentType: 'image/jpeg', kind: IMAGE }),
    ValidationError,
  );
});

test('inspect rejects svg payloads', () => {
  assert.throws(
    () => inspect(SVG_STUB, { declaredContentType: 'image/svg+xml', kind: IMAGE }),
    ValidationError,
  );
});

test('inspect rejects a pdf when an image is expected', () => {
  assert.throws(() => inspect(PDF_STUB, { kind: IMAGE }), ValidationError);
});

test('inspect rejects empty input', () => {
  assert.throws(() => inspect(Buffer.alloc(0), { kind: IMAGE }), ValidationError);
});

test('inspect enforces the size limit', () => {
  assert.throws(() => inspect(PNG_1PX, { kind: IMAGE, maxBytes: 10 }), PayloadTooLarge);
});

test('polyglot image carrying script is rejected', () => {
  const poisoned = Buffer.concat([
    JPEG_STUB,
    Buffer.from('<script>alert(1)</script>'),
    Buffer.alloc(32),
  ]);
  assert.throws(() => inspect(poisoned, { kind: IMAGE }), ValidationError);
});
