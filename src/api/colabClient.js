export function normalizeColabUrl(raw) {
  const s = String(raw || '').trim().replace(/\/+$/, '');
  if (!s) return '';
  if (/^https?:\/\//i.test(s)) return s;
  return `https://${s}`;
}

export function isColabNotebookUrl(raw) {
  return /colab\.research\.google\.com/i.test(String(raw || ''));
}

function buildHeaders(token, extra = {}) {
  const h = { ...extra };
  if (token && String(token).trim()) {
    h['X-Hana-Token'] = String(token).trim();
  }
  return h;
}

function friendlyError(err, status = 0, detail = '') {
  if (status === 401) {
    return 'Token keamanan tidak valid. Periksa kembali Token Sesi dari Cell 4 Colab.';
  }
  if (status === 400) {
    return detail || 'Permintaan tidak valid. Periksa kembali data video.';
  }
  if (status === 404) {
    return detail || 'Data atau job tidak ditemukan di server Colab.';
  }
  if (status === 413) {
    return 'Ukuran video terlalu besar (maksimal 1 GB).';
  }
  if (detail) return detail;
  if (err?.name === 'AbortError') {
    return 'Koneksi ke Google Colab timeout. Pastikan Cell 4 masih berjalan.';
  }
  return 'Tidak dapat terhubung ke server Colab. Pastikan Cloudflare Tunnel aktif dan URL benar.';
}

async function fetchJson(url, options = {}, timeoutMs = 15000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const resp = await fetch(url, { ...options, signal: controller.signal });
    const text = await resp.text();
    let json = null;
    try {
      json = text ? JSON.parse(text) : null;
    } catch {
      json = null;
    }
    if (!resp.ok) {
      throw new Error(friendlyError(null, resp.status, json?.detail || ''));
    }
    return json;
  } catch (err) {
    if (
      err instanceof Error &&
      /(Token|Permintaan|Ukuran|Data atau job|tidak valid|tidak ditemukan|Link video|Durasi klip|Video sumber|cookies|kosong|masih live)/i.test(
        err.message,
      )
    ) {
      throw err;
    }
    throw new Error(friendlyError(err));
  } finally {
    clearTimeout(timer);
  }
}

export async function checkHealth(baseUrl, token = '') {
  const url = `${normalizeColabUrl(baseUrl)}/api/health`;
  return fetchJson(url, { headers: buildHeaders(token) }, 12000);
}

export function uploadVideo(baseUrl, token, file, onProgress) {
  return new Promise((resolve, reject) => {
    const url = `${normalizeColabUrl(baseUrl)}/api/upload-video`;
    const xhr = new XMLHttpRequest();
    xhr.open('POST', url, true);
    if (token && String(token).trim()) {
      xhr.setRequestHeader('X-Hana-Token', String(token).trim());
    }
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && typeof onProgress === 'function') {
        onProgress((e.loaded / e.total) * 100, e.loaded, e.total);
      }
    };
    xhr.onload = () => {
      let parsed = null;
      try {
        parsed = xhr.responseText ? JSON.parse(xhr.responseText) : null;
      } catch {
        parsed = null;
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(parsed);
      } else {
        reject(new Error(friendlyError(null, xhr.status, parsed?.detail || '')));
      }
    };
    xhr.onerror = () => reject(new Error(friendlyError(null)));
    xhr.ontimeout = () => reject(new Error('Upload video timeout. Periksa koneksi internetmu.'));
    const fd = new FormData();
    fd.append('file', file);
    xhr.send(fd);
  });
}

export async function startClipJob(baseUrl, token, payload) {
  const url = `${normalizeColabUrl(baseUrl)}/api/clip-jobs`;
  return fetchJson(
    url,
    {
      method: 'POST',
      headers: buildHeaders(token, { 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    },
    20000,
  );
}

export async function getJob(baseUrl, token, jobId) {
  const url = `${normalizeColabUrl(baseUrl)}/api/jobs/${encodeURIComponent(jobId)}`;
  return fetchJson(url, { headers: buildHeaders(token) }, 15000);
}

export async function cancelJob(baseUrl, token, jobId) {
  const url = `${normalizeColabUrl(baseUrl)}/api/jobs/${encodeURIComponent(jobId)}/cancel`;
  return fetchJson(
    url,
    { method: 'POST', headers: buildHeaders(token) },
    10000,
  );
}

export async function rerenderClip(baseUrl, token, jobId, clipId, patch) {
  const url = `${normalizeColabUrl(baseUrl)}/api/jobs/${encodeURIComponent(jobId)}/clips/${encodeURIComponent(clipId)}/rerender`;
  return fetchJson(
    url,
    {
      method: 'POST',
      headers: buildHeaders(token, { 'Content-Type': 'application/json' }),
      body: JSON.stringify(patch),
    },
    20000,
  );
}

export async function createManualClip(baseUrl, token, jobId, payload) {
  const url = `${normalizeColabUrl(baseUrl)}/api/jobs/${encodeURIComponent(jobId)}/clips`;
  return fetchJson(
    url,
    {
      method: 'POST',
      headers: buildHeaders(token, { 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    },
    20000,
  );
}

export async function uploadCookiesFile(baseUrl, token, file) {
  const url = `${normalizeColabUrl(baseUrl)}/api/cookies`;
  const fd = new FormData();
  fd.append('file', file);
  return fetchJson(
    url,
    {
      method: 'POST',
      headers: buildHeaders(token),
      body: fd,
    },
    15000,
  );
}

export async function deleteCookies(baseUrl, token) {
  const url = `${normalizeColabUrl(baseUrl)}/api/cookies`;
  return fetchJson(
    url,
    {
      method: 'DELETE',
      headers: buildHeaders(token),
    },
    10000,
  );
}

export function buildClipAssetUrl(baseUrl, token, jobId, clipId, asset, cacheBust = 1) {
  const base = `${normalizeColabUrl(baseUrl)}/api/jobs/${encodeURIComponent(jobId)}/clips/${encodeURIComponent(clipId)}/${asset}`;
  const params = new URLSearchParams();
  const t = String(token || '').trim();
  if (t) params.set('token', t);
  if (cacheBust) params.set('v', String(cacheBust));
  const qs = params.toString();
  return qs ? `${base}?${qs}` : base;
}
