import { readFile, writeFile } from 'node:fs/promises';
import { basename } from 'node:path';

import { GitStore } from './client.js';
import { configFromEnv } from './config.js';
import { GitStoreError } from './errors.js';
import { parseKey } from './keys.js';
import { signedPath } from './signing.js';

const USAGE = `gitstore - store and serve files from a private GitHub repository

  gitstore doctor
  gitstore put <file...> [--folder gallery] [--kind auto] [--message "text"]
  gitstore get <key> [--output path]
  gitstore ls [prefix] [--recursive]
  gitstore rm <key>
  gitstore url <key> [--ttl 900]
`;

function human(size) {
  const units = ['B', 'KB', 'MB', 'GB'];
  let value = size;
  for (const unit of units) {
    if (value < 1024 || unit === 'GB') return `${value.toFixed(1)} ${unit}`;
    value /= 1024;
  }
  return `${value.toFixed(1)} GB`;
}

function parseArgs(argv) {
  const positional = [];
  const flags = {};
  for (let i = 0; i < argv.length; i += 1) {
    const item = argv[i];
    if (item.startsWith('--')) {
      const name = item.slice(2);
      const next = argv[i + 1];
      if (next === undefined || next.startsWith('--')) {
        flags[name] = true;
      } else {
        flags[name] = next;
        i += 1;
      }
    } else {
      positional.push(item);
    }
  }
  return { positional, flags };
}

async function doctor(store) {
  const usage = await store.usage();
  process.stdout.write(`repository     : ${usage.repo}\n`);
  process.stdout.write(`default branch : ${usage.defaultBranch}\n`);
  process.stdout.write(`configured     : ${store.config.branch}\n`);
  process.stdout.write(`private        : ${usage.private}\n`);
  process.stdout.write(`stored         : ${human(usage.sizeBytes)}\n`);
  process.stdout.write(`root folder    : ${store.config.normalizedRoot}\n`);
  process.stdout.write(`max upload     : ${human(store.config.maxBytes)}\n`);
  process.stdout.write(`signing secret : ${store.config.signingSecret ? 'set' : 'not set'}\n`);

  if (!usage.private && !store.config.publicRepo) {
    process.stdout.write('\nWARNING: this repository is public. Every file you upload is world readable.\n');
    process.stdout.write('Make it private in Settings, or set GITSTORE_PUBLIC_REPO=true if that is intended.\n');
    return 1;
  }
  if (usage.sizeBytes > 900 * 1024 * 1024) {
    process.stdout.write('\nNOTE: the repository is close to the 1 GB soft limit GitHub recommends.\n');
  }
  return 0;
}

async function put(store, positional, flags) {
  if (positional.length === 0) {
    process.stderr.write('put needs at least one file path\n');
    return 1;
  }

  const uploads = [];
  for (const path of positional) {
    uploads.push({
      data: await readFile(path),
      folder: flags.folder ?? 'uploads',
      filename: basename(path),
      kind: flags.kind ?? 'auto',
    });
  }

  const stored =
    uploads.length > 1
      ? await store.putMany(uploads, { message: flags.message ?? null })
      : [
          await store.put(uploads[0].data, uploads[0].folder, {
            filename: uploads[0].filename,
            kind: uploads[0].kind,
            message: flags.message ?? null,
          }),
        ];

  for (const item of stored) {
    process.stdout.write(`${item.key}  ${human(item.size)}  ${item.mediaType}\n`);
  }
  return 0;
}

async function get(store, positional, flags) {
  const data = await store.get(positional[0]);
  if (flags.output) {
    await writeFile(flags.output, data);
    process.stdout.write(`wrote ${human(data.length)} to ${flags.output}\n`);
  } else {
    process.stdout.write(data);
  }
  return 0;
}

async function ls(store, positional, flags) {
  const prefix = positional[0] ?? '';
  const entries = flags.recursive ? await store.walk(prefix) : await store.list(prefix);
  let total = 0;
  for (const entry of entries) {
    total += entry.size;
    process.stdout.write(`${human(entry.size).padStart(10)}  ${entry.key}\n`);
  }
  process.stdout.write(`${entries.length} objects, ${human(total)}\n`);
  return 0;
}

async function rm(store, positional) {
  const removed = await store.delete(positional[0]);
  process.stdout.write(`${removed ? 'deleted' : 'not found'}: ${positional[0]}\n`);
  return removed ? 0 : 1;
}

async function url(store, positional, flags) {
  const key = parseKey(store.config.normalizedRoot, positional[0]);
  process.stdout.write(`raw : ${store.rawUrl(key)}\n`);
  const cdn = store.cdnUrl(key);
  if (cdn) process.stdout.write(`cdn : ${cdn}\n`);
  if (store.config.signingSecret) {
    const ttl = Number.parseInt(flags.ttl ?? '900', 10);
    process.stdout.write(`signed : ${signedPath('/media', key, store.config.signingSecret, ttl)}\n`);
  }
  return 0;
}

const COMMANDS = { doctor, put, get, ls, rm, url };

export async function main(argv = process.argv.slice(2)) {
  const [command, ...rest] = argv;
  if (!command || command === 'help' || command === '--help') {
    process.stdout.write(USAGE);
    return command ? 0 : 1;
  }

  const handler = COMMANDS[command];
  if (!handler) {
    process.stderr.write(`unknown command: ${command}\n\n${USAGE}`);
    return 1;
  }

  const { positional, flags } = parseArgs(rest);

  try {
    const store = new GitStore(configFromEnv());
    return await handler(store, positional, flags);
  } catch (error) {
    if (error instanceof GitStoreError) {
      process.stderr.write(`${error.code}: ${error.message}\n`);
      return 1;
    }
    throw error;
  }
}
