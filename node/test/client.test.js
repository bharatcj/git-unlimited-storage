import assert from 'node:assert/strict';
import { test } from 'node:test';

import { GitStore } from '../src/client.js';
import { createConfig } from '../src/config.js';
import { ObjectNotFound, ValidationError } from '../src/errors.js';
import { JPEG_STUB, PDF_STUB, PNG_1PX, createFakeGitHub } from '../fixtures/fake-github.js';

function makeStore(overrides = {}) {
  const github = createFakeGitHub();
  const config = createConfig({
    token: 'test-token',
    repo: 'acme/storage',
    branch: 'main',
    root: 'media',
    retries: 0,
    shardByDate: false,
    fetch: github.fetch,
    ...overrides,
  });
  return { store: new GitStore(config), github };
}

test('put stores bytes and returns metadata', async () => {
  const { store, github } = makeStore();
  const stored = await store.put(PNG_1PX, 'avatars', { contentType: 'image/png' });

  assert.ok(stored.key.startsWith('media/avatars/'));
  assert.equal(stored.ext, 'png');
  assert.equal(stored.mediaType, 'image/png');
  assert.equal(stored.size, PNG_1PX.length);
  assert.deepEqual(github.files.get(stored.key), PNG_1PX);
  assert.ok(stored.publicPath.startsWith('/avatars/'));
  assert.equal(stored.cdnUrl, null);
});

test('put rejects a disguised payload', async () => {
  const { store } = makeStore();
  await assert.rejects(
    store.put(PDF_STUB, 'avatars', { contentType: 'image/png', kind: 'image' }),
    ValidationError,
  );
});

test('get round trips the stored bytes', async () => {
  const { store } = makeStore();
  const stored = await store.put(JPEG_STUB, 'gallery');
  assert.deepEqual(await store.get(stored.key), JPEG_STUB);
});

test('get raises for a missing object', async () => {
  const { store } = makeStore();
  await assert.rejects(store.get('gallery/missing.png'), ObjectNotFound);
});

test('head and exists agree', async () => {
  const { store } = makeStore();
  const stored = await store.put(PNG_1PX, 'gallery');
  const info = await store.head(stored.key);

  assert.equal(info.size, PNG_1PX.length);
  assert.equal(await store.exists(stored.key), true);
  assert.equal(await store.exists('gallery/nope.png'), false);
});

test('overwriting an existing key supplies the current sha', async () => {
  const { store, github } = makeStore();
  const first = await store.put(PNG_1PX, 'avatars');
  const second = await store.put(JPEG_STUB, 'avatars', { key: first.key, kind: 'image' });

  assert.equal(second.key, first.key);
  assert.deepEqual(github.files.get(first.key), JPEG_STUB);
});

test('delete removes the object once', async () => {
  const { store, github } = makeStore();
  const stored = await store.put(PNG_1PX, 'avatars');

  assert.equal(await store.delete(stored.key), true);
  assert.equal(github.files.has(stored.key), false);
  assert.equal(await store.delete(stored.key), false);
});

test('list returns folder contents', async () => {
  const { store } = makeStore();
  await store.put(PNG_1PX, 'gallery', { filename: 'one.png' });
  await store.put(JPEG_STUB, 'gallery', { filename: 'two.jpg' });

  const entries = await store.list('gallery');
  assert.equal(entries.length, 2);
  assert.ok(entries.every((entry) => entry.key.startsWith('media/gallery/')));
});

test('putMany writes every file in a single commit', async () => {
  const { store, github } = makeStore();
  const before = github.state.commits;

  const results = await store.putMany([
    { data: PNG_1PX, folder: 'gallery' },
    { data: JPEG_STUB, folder: 'gallery' },
    { data: PDF_STUB, folder: 'docs', kind: 'document' },
  ]);

  assert.equal(results.length, 3);
  assert.equal(github.state.commits, before + 1);
  for (const result of results) {
    assert.ok(github.files.has(result.key));
  }
});

test('walk lists every blob under a prefix', async () => {
  const { store } = makeStore();
  await store.put(PNG_1PX, 'gallery', { filename: 'one.png' });
  await store.put(PDF_STUB, 'docs', { filename: 'terms.pdf', kind: 'document' });

  const gallery = await store.walk('gallery');
  assert.equal(gallery.length, 1);
  assert.ok(gallery[0].key.startsWith('media/gallery/'));
});

test('usage reports a private repository', async () => {
  const { store } = makeStore();
  const usage = await store.usage();
  assert.equal(usage.private, true);
  await store.assertPrivate();
});

test('traversal keys are rejected', async () => {
  const { store } = makeStore();
  await assert.rejects(store.get('../../.git/config'), ValidationError);
});

test('public repositories expose a jsDelivr url', async () => {
  const { store } = makeStore({ publicRepo: true });
  const stored = await store.put(PNG_1PX, 'public');
  assert.ok(stored.cdnUrl.startsWith('https://cdn.jsdelivr.net/gh/acme/storage@main/'));
});

test('concurrent writes are serialized', async () => {
  const { store, github } = makeStore();
  const results = await Promise.all([
    store.put(PNG_1PX, 'gallery', { filename: 'a.png' }),
    store.put(JPEG_STUB, 'gallery', { filename: 'b.jpg' }),
    store.put(PNG_1PX, 'gallery', { filename: 'c.png' }),
  ]);

  assert.equal(new Set(results.map((item) => item.key)).size, 3);
  assert.equal(github.state.commits, 3);
});
