import {
  ConflictError,
  GitStoreError,
  ObjectNotFound,
  RateLimited,
  UpstreamError,
  ValidationError,
} from './errors.js';
import { buildKey, digest, parseKey, stripRoot } from './keys.js';
import { DOCUMENT, IMAGE, inspect, inspectAuto } from './validation.js';

const API_VERSION = '2022-11-28';
const USER_AGENT = 'gitstore-node';
const FILE_MODE = '100644';
const RETRYABLE_STATUS = new Set([409, 422, 429, 500, 502, 503, 504]);

function encodePath(key) {
  return key.split('/').map(encodeURIComponent).join('/');
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export class GitStore {
  constructor(config) {
    this.config = config;
    this.fetch = config.fetch;
    this.writeQueue = Promise.resolve();
  }

  serialize(task) {
    const run = this.writeQueue.then(() => task());
    this.writeQueue = run.then(
      () => undefined,
      () => undefined,
    );
    return run;
  }

  headers(accept = 'application/vnd.github+json') {
    return {
      Authorization: `Bearer ${this.config.token}`,
      Accept: accept,
      'X-GitHub-Api-Version': API_VERSION,
      'User-Agent': USER_AGENT,
      ...this.config.extraHeaders,
    };
  }

  repoUrl() {
    return `${this.config.apiBase.replace(/\/+$/, '')}/repos/${this.config.repo}`;
  }

  apiUrl(path) {
    return `${this.repoUrl()}/${String(path).replace(/^\/+/, '')}`;
  }

  rawUrl(key) {
    const base = this.config.rawBase.replace(/\/+$/, '');
    return `${base}/${this.config.repo}/${this.config.branch}/${encodePath(key)}`;
  }

  cdnUrl(key, ref = null) {
    if (!this.config.publicRepo) return null;
    const base = this.config.cdnBase.replace(/\/+$/, '');
    return `${base}/${this.config.repo}@${ref ?? this.config.branch}/${encodePath(key)}`;
  }

  publicPath(key) {
    return `/${stripRoot(this.config.normalizedRoot, key)}`;
  }

  static retryAfter(response) {
    const header = response.headers.get('retry-after');
    if (header) {
      const parsed = Number.parseFloat(header);
      if (!Number.isNaN(parsed)) return parsed * 1000;
    }
    if (response.headers.get('x-ratelimit-remaining') === '0') return 60000;
    return null;
  }

  async raiseForStatus(response, key) {
    const body = await response.text();
    const snippet = body.slice(0, 200);

    if (response.status === 404) {
      throw new ObjectNotFound(key ? `No object stored at ${key}` : 'Object not found');
    }
    if ((response.status === 401 || response.status === 403) && /rate limit/i.test(body)) {
      throw new RateLimited('GitHub rate limited this token', {
        retryAfter: GitStore.retryAfter(response),
        detail: snippet,
      });
    }
    if (response.status === 401 || response.status === 403) {
      throw new UpstreamError('GitHub rejected the credentials for this repository', {
        detail: snippet,
      });
    }
    if (response.status === 409) {
      throw new ConflictError('The branch moved while writing, retry the operation', {
        detail: snippet,
      });
    }
    if (response.status === 422) {
      throw new UpstreamError('GitHub rejected the payload', { detail: snippet });
    }
    throw new UpstreamError(`GitHub responded with ${response.status}`, { detail: snippet });
  }

  async backoff(attempt, retryAfter) {
    const delay =
      retryAfter !== null && retryAfter !== undefined
        ? Math.min(retryAfter, 60000)
        : Math.min(2 ** attempt, 16) * 1000 * (0.5 + Math.random() / 2);
    await sleep(delay);
  }

  async request(method, url, { body = null, accept, allow404 = false, key = null } = {}) {
    let attempt = 0;

    for (;;) {
      let response;
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), this.config.timeout);

      try {
        response = await this.fetch(url, {
          method,
          headers: this.headers(accept),
          body: body === null ? undefined : JSON.stringify(body),
          signal: controller.signal,
        });
      } catch (error) {
        if (attempt >= this.config.retries) {
          throw new UpstreamError('Could not reach GitHub', { detail: String(error) });
        }
        await this.backoff(attempt, null);
        attempt += 1;
        continue;
      } finally {
        clearTimeout(timer);
      }

      if (allow404 && response.status === 404) return response;
      if (response.ok) return response;
      if (RETRYABLE_STATUS.has(response.status) && attempt < this.config.retries) {
        await this.backoff(attempt, GitStore.retryAfter(response));
        attempt += 1;
        continue;
      }
      await this.raiseForStatus(response, key);
    }
  }

  detect(buffer, contentType, kind) {
    if (kind === 'auto') {
      return inspectAuto(buffer, {
        declaredContentType: contentType,
        kinds: [IMAGE, DOCUMENT],
        maxBytes: this.config.maxBytes,
      });
    }
    return inspect(buffer, {
      declaredContentType: contentType,
      kind,
      maxBytes: this.config.maxBytes,
    });
  }

  resolveKey(buffer, found, options) {
    if (options.key) return parseKey(this.config.normalizedRoot, options.key);
    return buildKey(this.config.normalizedRoot, options.folder ?? 'uploads', found.ext, {
      raw: buffer,
      filename: options.filename ?? null,
      shardByDate: this.config.shardByDate,
      contentAddressed: this.config.contentAddressed,
    });
  }

  stored(key, buffer, found, blobSha, commitSha) {
    return {
      key,
      size: buffer.length,
      ext: found.ext,
      mediaType: found.mediaType,
      kind: found.kind,
      checksum: digest(buffer),
      blobSha,
      commitSha,
      rawUrl: this.rawUrl(key),
      cdnUrl: this.cdnUrl(key),
      publicPath: this.publicPath(key),
    };
  }

  committer() {
    return { name: this.config.committerName, email: this.config.committerEmail };
  }

  async put(data, folder = 'uploads', options = {}) {
    const buffer = Buffer.isBuffer(data) ? data : Buffer.from(data);
    const { filename = null, contentType = null, kind = 'auto', key = null, message = null } = options;

    const found = this.detect(buffer, contentType, kind);
    const objectKey = this.resolveKey(buffer, found, { folder, filename, key });

    if (this.config.contentAddressed && !key) {
      const existing = await this.head(objectKey);
      if (existing && existing.size === buffer.length) {
        return this.stored(objectKey, buffer, found, existing.blobSha, null);
      }
    }

    const response = await this.serialize(async () => {
      const current = await this.head(objectKey);
      const payload = {
        message: message ?? `store ${stripRoot(this.config.normalizedRoot, objectKey)}`,
        content: buffer.toString('base64'),
        branch: this.config.branch,
        committer: this.committer(),
      };
      if (current) payload.sha = current.blobSha;
      return this.request('PUT', this.apiUrl(`contents/${encodePath(objectKey)}`), {
        body: payload,
        key: objectKey,
      });
    });

    const body = await response.json();
    return this.stored(
      objectKey,
      buffer,
      found,
      body?.content?.sha ?? '',
      body?.commit?.sha ?? null,
    );
  }

  async putMany(uploads, { message = null } = {}) {
    if (!uploads || uploads.length === 0) return [];

    const prepared = uploads.map((upload) => {
      const buffer = Buffer.isBuffer(upload.data) ? upload.data : Buffer.from(upload.data);
      const found = this.detect(buffer, upload.contentType ?? null, upload.kind ?? 'auto');
      const key = this.resolveKey(buffer, found, {
        folder: upload.folder ?? 'uploads',
        filename: upload.filename ?? null,
        key: upload.key ?? null,
      });
      return { key, buffer, found };
    });

    return this.serialize(async () => {
      const branch = encodeURIComponent(this.config.branch);

      const refResponse = await this.request('GET', this.apiUrl(`git/ref/heads/${branch}`));
      const baseCommitSha = (await refResponse.json()).object.sha;

      const commitResponse = await this.request('GET', this.apiUrl(`git/commits/${baseCommitSha}`));
      const baseTreeSha = (await commitResponse.json()).tree.sha;

      const tree = [];
      for (const item of prepared) {
        const blobResponse = await this.request('POST', this.apiUrl('git/blobs'), {
          body: { content: item.buffer.toString('base64'), encoding: 'base64' },
        });
        const blobSha = (await blobResponse.json()).sha;
        tree.push({ path: item.key, mode: FILE_MODE, type: 'blob', sha: blobSha });
      }

      const treeResponse = await this.request('POST', this.apiUrl('git/trees'), {
        body: { base_tree: baseTreeSha, tree },
      });
      const treeSha = (await treeResponse.json()).sha;

      const newCommit = await this.request('POST', this.apiUrl('git/commits'), {
        body: {
          message: message ?? `store ${prepared.length} objects`,
          tree: treeSha,
          parents: [baseCommitSha],
          committer: this.committer(),
        },
      });
      const commitSha = (await newCommit.json()).sha;

      await this.request('PATCH', this.apiUrl(`git/refs/heads/${branch}`), {
        body: { sha: commitSha, force: false },
      });

      return prepared.map((item, index) =>
        this.stored(item.key, item.buffer, item.found, tree[index].sha, commitSha),
      );
    });
  }

  async head(key) {
    const objectKey = parseKey(this.config.normalizedRoot, key);
    const url = `${this.apiUrl(`contents/${encodePath(objectKey)}`)}?ref=${encodeURIComponent(this.config.branch)}`;
    const response = await this.request('GET', url, { allow404: true, key: objectKey });
    if (response.status === 404) return null;

    const body = await response.json();
    if (Array.isArray(body)) {
      throw new ValidationError('That key points at a directory, not an object');
    }
    return {
      key: objectKey,
      size: Number(body.size ?? 0),
      blobSha: body.sha ?? '',
      rawUrl: this.rawUrl(objectKey),
    };
  }

  async exists(key) {
    return (await this.head(key)) !== null;
  }

  async fetchRaw(key) {
    const objectKey = parseKey(this.config.normalizedRoot, key);
    let response;
    try {
      response = await this.fetch(this.rawUrl(objectKey), {
        headers: {
          Authorization: `Bearer ${this.config.token}`,
          'User-Agent': USER_AGENT,
        },
        redirect: 'follow',
      });
    } catch (error) {
      throw new UpstreamError('Could not reach GitHub raw storage', { detail: String(error) });
    }
    if (response.status === 404) throw new ObjectNotFound(`No object stored at ${objectKey}`);
    if (!response.ok) {
      throw new UpstreamError(`GitHub raw storage responded with ${response.status}`);
    }
    return response;
  }

  async get(key) {
    const response = await this.fetchRaw(key);
    return Buffer.from(await response.arrayBuffer());
  }

  async stream(key) {
    const response = await this.fetchRaw(key);
    return response.body;
  }

  async delete(key, { message = null } = {}) {
    const objectKey = parseKey(this.config.normalizedRoot, key);
    return this.serialize(async () => {
      const current = await this.head(objectKey);
      if (!current) return false;
      await this.request('DELETE', this.apiUrl(`contents/${encodePath(objectKey)}`), {
        body: {
          message: message ?? `remove ${stripRoot(this.config.normalizedRoot, objectKey)}`,
          sha: current.blobSha,
          branch: this.config.branch,
          committer: this.committer(),
        },
        key: objectKey,
      });
      return true;
    });
  }

  async list(prefix = '') {
    const root = this.config.normalizedRoot;
    const target = prefix ? parseKey(root, prefix) : root;
    const url = `${this.apiUrl(`contents/${encodePath(target)}`)}?ref=${encodeURIComponent(this.config.branch)}`;
    const response = await this.request('GET', url, { allow404: true });
    if (response.status === 404) return [];

    const body = await response.json();
    const entries = Array.isArray(body) ? body : [body];
    return entries
      .filter((item) => item.type === 'file')
      .map((item) => ({
        key: item.path,
        size: Number(item.size ?? 0),
        blobSha: item.sha ?? '',
        rawUrl: this.rawUrl(item.path),
      }));
  }

  async walk(prefix = '') {
    const branch = encodeURIComponent(this.config.branch);
    const response = await this.request('GET', this.apiUrl(`git/trees/${branch}?recursive=1`));
    const body = await response.json();
    const root = this.config.normalizedRoot;
    const scope = prefix ? parseKey(root, prefix) : root;

    return (body.tree ?? [])
      .filter((item) => item.type === 'blob' && (!scope || item.path.startsWith(scope)))
      .map((item) => ({
        key: item.path,
        size: Number(item.size ?? 0),
        blobSha: item.sha ?? '',
        rawUrl: this.rawUrl(item.path),
      }));
  }

  async usage() {
    const response = await this.request('GET', this.repoUrl());
    const body = await response.json();
    return {
      repo: body.full_name ?? this.config.repo,
      private: Boolean(body.private),
      sizeBytes: Number(body.size ?? 0) * 1024,
      defaultBranch: body.default_branch ?? this.config.branch,
    };
  }

  async assertPrivate() {
    const info = await this.usage();
    if (!info.private && !this.config.publicRepo) {
      throw new ValidationError(
        `${info.repo} is a public repository. ` +
          'Make it private or set publicRepo: true if the files really are public.',
      );
    }
  }
}

export { GitStoreError };
