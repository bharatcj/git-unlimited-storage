import { readFile } from 'node:fs/promises';
import { basename } from 'node:path';

import { GitStore, configFromEnv } from '../src/index.js';

async function main() {
  const paths = process.argv.slice(2);
  const store = new GitStore(configFromEnv());

  await store.assertPrivate();

  const usage = await store.usage();
  process.stdout.write(`repository : ${usage.repo}\n`);
  process.stdout.write(`private    : ${usage.private}\n`);
  process.stdout.write(`size       : ${(usage.sizeBytes / 1024 / 1024).toFixed(2)} MB\n\n`);

  if (paths.length === 0) {
    process.stdout.write('Pass one or more file paths to upload them.\n');
    return;
  }

  const uploads = [];
  for (const path of paths) {
    uploads.push({ data: await readFile(path), folder: 'gallery', filename: basename(path) });
  }

  const stored = await store.putMany(uploads, { message: `add ${uploads.length} files` });

  for (const item of stored) {
    process.stdout.write(`key      : ${item.key}\n`);
    process.stdout.write(`size     : ${item.size} bytes\n`);
    process.stdout.write(`type     : ${item.mediaType}\n`);
    process.stdout.write(`checksum : ${item.checksum.slice(0, 16)}\n`);
    process.stdout.write(`serve at : ${item.publicPath}\n\n`);
  }

  const listing = await store.list('gallery');
  process.stdout.write(`gallery now holds ${listing.length} objects\n`);
}

main().catch((error) => {
  process.stderr.write(`${error.message}\n`);
  process.exitCode = 1;
});
