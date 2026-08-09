import { ConfigError } from './errors.js';

export const DEFAULT_API_BASE = 'https://api.github.com';
export const DEFAULT_RAW_BASE = 'https://raw.githubusercontent.com';
export const DEFAULT_CDN_BASE = 'https://cdn.jsdelivr.net/gh';
export const DEFAULT_MAX_BYTES = 25 * 1024 * 1024;
export const HARD_BLOB_LIMIT = 100 * 1024 * 1024;

const TRUTHY = new Set(['1', 'true', 'yes', 'on']);

function readBool(raw, fallback) {
  if (raw === undefined || raw === null || raw === '') return fallback;
  return TRUTHY.has(String(raw).trim().toLowerCase());
}

function readInt(raw, fallback) {
  if (raw === undefined || raw === null || raw === '') return fallback;
  const parsed = Number.parseInt(raw, 10);
  if (Number.isNaN(parsed)) throw new ConfigError(`Expected an integer, got ${raw}`);
  return parsed;
}

export function createConfig(options = {}) {
  const config = {
    token: options.token ?? '',
    repo: options.repo ?? '',
    branch: options.branch ?? 'main',
    root: options.root ?? 'media',
    maxBytes: options.maxBytes ?? DEFAULT_MAX_BYTES,
    timeout: options.timeout ?? 30000,
    retries: options.retries ?? 3,
    committerName: options.committerName ?? 'gitstore',
    committerEmail: options.committerEmail ?? 'gitstore@users.noreply.github.com',
    publicRepo: options.publicRepo ?? false,
    shardByDate: options.shardByDate ?? true,
    contentAddressed: options.contentAddressed ?? false,
    signingSecret: options.signingSecret ?? '',
    apiBase: options.apiBase ?? DEFAULT_API_BASE,
    rawBase: options.rawBase ?? DEFAULT_RAW_BASE,
    cdnBase: options.cdnBase ?? DEFAULT_CDN_BASE,
    extraHeaders: options.extraHeaders ?? {},
    fetch: options.fetch ?? globalThis.fetch,
  };

  if (!config.token) throw new ConfigError('A GitHub token is required');
  if (!config.repo || config.repo.split('/').length !== 2) {
    throw new ConfigError("repo must look like 'owner/name'");
  }
  const [owner, name] = config.repo.split('/');
  if (!owner || !name) throw new ConfigError("repo must look like 'owner/name'");
  if (!config.branch) throw new ConfigError('branch cannot be empty');
  if (config.maxBytes <= 0) throw new ConfigError('maxBytes must be positive');
  if (config.maxBytes > HARD_BLOB_LIMIT) {
    throw new ConfigError('maxBytes cannot exceed the 100 MB GitHub blob ceiling');
  }
  if (config.retries < 0) throw new ConfigError('retries cannot be negative');
  if (typeof config.fetch !== 'function') {
    throw new ConfigError('No fetch implementation available, Node 18 or newer is required');
  }

  config.owner = owner;
  config.name = name;
  config.normalizedRoot = config.root.replace(/^\/+|\/+$/g, '');
  return Object.freeze(config);
}

export function configFromEnv(prefix = 'GITSTORE_', env = process.env) {
  const read = (key) => env[prefix + key];
  const token = read('TOKEN') || env.GITHUB_TOKEN || '';
  const repo = read('REPO') || '';

  if (!token) {
    throw new ConfigError(`Set ${prefix}TOKEN to a GitHub token with contents write access`);
  }
  if (!repo) {
    throw new ConfigError(`Set ${prefix}REPO to the private storage repository, e.g. owner/name`);
  }

  return createConfig({
    token,
    repo,
    branch: read('BRANCH') || 'main',
    root: read('ROOT') || 'media',
    maxBytes: readInt(read('MAX_BYTES'), DEFAULT_MAX_BYTES),
    timeout: readInt(read('TIMEOUT'), 30000),
    retries: readInt(read('RETRIES'), 3),
    committerName: read('COMMITTER_NAME') || 'gitstore',
    committerEmail: read('COMMITTER_EMAIL') || 'gitstore@users.noreply.github.com',
    publicRepo: readBool(read('PUBLIC_REPO'), false),
    shardByDate: readBool(read('SHARD_BY_DATE'), true),
    contentAddressed: readBool(read('CONTENT_ADDRESSED'), false),
    signingSecret: read('SIGNING_SECRET') || '',
    apiBase: read('API_BASE') || DEFAULT_API_BASE,
    rawBase: read('RAW_BASE') || DEFAULT_RAW_BASE,
    cdnBase: read('CDN_BASE') || DEFAULT_CDN_BASE,
  });
}
