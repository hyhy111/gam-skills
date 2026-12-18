import { createHash } from 'node:crypto';
import { createReadStream } from 'node:fs';
import { setTimeout as sleep } from 'node:timers/promises';
import { open, rm } from 'node:fs/promises';
import { join } from 'node:path';

const repo = 'hyhy111/game-assets-maker';
const suffix = { darwin: 'macos-arm64.dmg', win32: 'windows-x64-Setup.exe' };

export function version(value) {
  if (typeof value !== 'string' || !/^v?\d{1,9}\.\d{1,9}\.\d{1,9}$/.test(value)) {
    throw new Error('Expected a stable version such as 1.0.5');
  }
  return value.replace(/^v/, '');
}

export function compare(a, b) {
  const right = version(b).split('.');
  return version(a).split('.').map((n, i) => n - right[i]).find(Boolean) || 0;
}

async function request(url, timeout = 30000) {
  const response = await fetch(url, {
    headers: { 'User-Agent': 'gam-install' },
    signal: AbortSignal.timeout(timeout),
  });
  if (!response.ok) throw new Error(`GitHub HTTP ${response.status} for ${url}`);
  if (response.url && !response.url.startsWith('https://')) throw new Error('Insecure redirect');
  return response;
}

export async function release(platform, requested) {
  const endpoint = requested ? 'tags/v' + version(requested) : 'latest';
  const info = await (await request(`https://api.github.com/repos/${repo}/releases/${endpoint}`)).json();
  const target = version(info.tag_name);
  if (info.draft || info.prerelease || (requested && version(requested) !== target)) {
    throw new Error('Unexpected release tag or non-stable release');
  }
  const name = `GameAssetsMaker-${target}-${suffix[platform]}`;
  const url = `https://github.com/${repo}/releases/download/${info.tag_name}/${name}`;
  const asset = info.assets.find(a => a.name === name && a.browser_download_url === url);
  if (!asset || !Number.isSafeInteger(asset.size) || asset.size <= 0) {
    throw new Error(`Missing official installer: ${name}`);
  }
  let sha256;
  if (asset.digest != null) {
    sha256 = /^sha256:([a-f0-9]{64})$/i.exec(asset.digest)?.[1];
  } else if (info.assets.some(a => a.name === name + '.sha256' && a.browser_download_url === url + '.sha256')) {
    const checksum = (await (await request(url + '.sha256')).text()).trim();
    const match = /^([a-f0-9]{64})[ \t]+\*?(.+)$/i.exec(checksum);
    if (match?.[2] === name) sha256 = match[1];
  }
  if (!sha256) throw new Error('No valid SHA-256 for ' + name);
  return { version: target, name, url, size: asset.size, sha256: sha256.toLowerCase() };
}

const partSize = 4 * 1024 * 1024;
const concurrency = 8;
const attempts = 6;

class InvalidDownload extends Error {}

async function writeAt(handle, bytes, offset) {
  let done = 0;
  while (done < bytes.length) {
    const { bytesWritten } = await handle.write(bytes, done, bytes.length - done, offset + done);
    if (!bytesWritten) throw new InvalidDownload('Could not write installer');
    done += bytesWritten;
  }
}

async function transfer(asset, handle) {
  const count = Math.ceil(asset.size / partSize);
  const stop = new AbortController();
  let endpoint = asset.url;
  let completed = 0, reported = 0, next = 1;

  function progress(size) {
    const step = Math.floor(size / asset.size * 10);
    if (step > reported && step < 10) {
      reported = step;
      console.error(`Downloaded ${step * 10}%`);
    }
  }

  async function part(index) {
    const start = index * partSize;
    const end = Math.min(asset.size, start + partSize) - 1;
    for (let attempt = 1; attempt <= attempts; attempt++) {
      stop.signal.throwIfAborted();
      const controller = new AbortController();
      const cancel = () => controller.abort();
      stop.signal.addEventListener('abort', cancel, { once: true });
      let timer = setTimeout(cancel, 100000);
      const url = endpoint;
      try {
        const response = await fetch(url, {
          headers: { 'User-Agent': 'gam-install', Range: `bytes=${start}-${end}`, 'Accept-Encoding': 'identity' },
          signal: controller.signal,
        });
        const final = new URL(response.url || url);
        if (final.protocol !== 'https:' || !['github.com', 'release-assets.githubusercontent.com'].includes(final.hostname)) {
          throw new InvalidDownload('Unexpected GitHub download host');
        }
        // Probe with the first part before starting workers. A 200 is already the full stream.
        const full = index === 0 && response.status === 200;
        if (!full && response.status !== 206) {
          const expired = url !== asset.url && [401, 403, 404].includes(response.status);
          if (expired && endpoint === url) endpoint = asset.url;
          const message = 'GitHub HTTP ' + response.status;
          if (expired || [408, 429].includes(response.status) || response.status >= 500) throw new Error(message);
          throw new InvalidDownload(message);
        }
        if (full) {
          clearTimeout(timer);
          timer = setTimeout(cancel, 2 * 60 * 60 * 1000);
        } else {
          if (response.headers.get('content-range') !== `bytes ${start}-${end}/${asset.size}`) {
            throw new InvalidDownload('Incorrect Content-Range');
          }
          // Reuse the temporary release URL only in memory. Never log its query string.
          if (final.hostname === 'release-assets.githubusercontent.com') endpoint = final.href;
        }
        const expected = full ? asset.size : end - start + 1;
        let received = 0;
        for await (const bytes of response.body) {
          if (received + bytes.length > expected) throw new InvalidDownload('Installer exceeds expected size');
          await writeAt(handle, bytes, start + received);
          received += bytes.length;
          if (full) progress(received);
        }
        if (received !== expected) throw new Error('Incomplete GitHub download');
        completed += received;
        progress(completed);
        return full;
      } catch (error) {
        cancel();
        if (stop.signal.aborted || error instanceof InvalidDownload || error.syscall === 'write' || attempt === attempts) {
          throw error;
        }
        console.error(`Retrying segment ${index + 1}/${count} (retry ${attempt}/${attempts - 1})`);
      } finally {
        clearTimeout(timer);
        stop.signal.removeEventListener('abort', cancel);
      }
      await sleep(attempt * 1000, undefined, { signal: stop.signal });
    }
  }

  if (await part(0) || count === 1) return;
  const workers = Array.from({ length: Math.min(count - 1, concurrency) }, async () => {
    while (next < count) await part(next++);
  });
  try {
    await Promise.all(workers);
  } finally {
    stop.abort();
    // Wait for pending writes before closing or removing the file on Windows.
    await Promise.allSettled(workers);
  }
}

// Verify the actual assembled file in offset order, independent of completion order.
export async function download(asset, dir) {
  const file = join(dir, asset.name);
  const handle = await open(file, 'wx', 0o600);
  try {
    try {
      await transfer(asset, handle);
    } finally {
      await handle.close();
    }
    const hash = createHash('sha256');
    let size = 0;
    for await (const chunk of createReadStream(file)) {
      hash.update(chunk);
      size += chunk.length;
    }
    if (size !== asset.size || hash.digest('hex') !== asset.sha256) {
      throw new Error('Installer size or SHA-256 mismatch');
    }
    return file;
  } catch (error) {
    await rm(file, { force: true });
    throw error;
  }
}
