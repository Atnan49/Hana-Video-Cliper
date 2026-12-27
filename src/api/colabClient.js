export function normalizeColabUrl(raw) {
  const s = String(raw || '').trim().replace(/\/+$/, '');
  if (!s) return '';
  if (/^https?:\/\//i.test(s)) return s;
  return `https://${s}`;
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
    return 'Token keamanan tidak valid. Periksa kembali token di Cell 9 Colab.';
  }
  if (status === 400) {
    return detail || 'Konfigurasi proyek tidak valid.';
  }
  if (status === 404) {
    return detail || 'Endpoint atau job render tidak ditemukan di server Colab.';
  }
  if (status === 413) {
    return 'Ukuran file terlalu besar (maksimal 30 MB).';
  }
  if (detail) return detail;
  if (err?.name === 'AbortError') {
    return 'Koneksi ke Google Colab timeout. Pastikan Cell 9 masih berjalan.';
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
    if (err instanceof Error && (err.message.includes('Token') || err.message.includes('Konfigurasi') || err.message.includes('Ukuran') || err.message.includes('Endpoint'))) {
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

export async function validateRemote(baseUrl, token, project) {
  const url = `${normalizeColabUrl(baseUrl)}/api/validate`;
  return fetchJson(
    url,
    {
      method: 'POST',
      headers: buildHeaders(token, { 'Content-Type': 'application/json' }),
      body: JSON.stringify({ project }),
    },
    15000,
  );
}

export async function fetchColabStoryboard(baseUrl, token, project, showSafeZone = false) {
  const url = `${normalizeColabUrl(baseUrl)}/api/preview-storyboard`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 35000);
  try {
    const resp = await fetch(url, {
      method: 'POST',
      headers: buildHeaders(token, { 'Content-Type': 'application/json' }),
      body: JSON.stringify({ project, show_safe_zone: showSafeZone }),
      signal: controller.signal,
    });
    if (!resp.ok) {
      let detail = '';
      try {
        detail = (await resp.json())?.detail || '';
      } catch {
        detail = '';
      }
      throw new Error(friendlyError(null, resp.status, detail));
    }
    const blob = await resp.blob();
    return URL.createObjectURL(blob);
  } catch (err) {
    throw err instanceof Error ? err : new Error(friendlyError(err));
  } finally {
    clearTimeout(timer);
  }
}

export async function uploadMedia(baseUrl, token, file, kind = 'image') {
  const url = `${normalizeColabUrl(baseUrl)}/api/upload-media`;
  const fd = new FormData();
  fd.append('file', file);
  fd.append('kind', kind);
  return fetchJson(
    url,
    {
      method: 'POST',
      headers: buildHeaders(token),
      body: fd,
    },
    45000,
  );
}

export async function startRender(baseUrl, token, project, quality = 'hd', filename = 'hana_video') {
  const url = `${normalizeColabUrl(baseUrl)}/api/render`;
  return fetchJson(
    url,
    {
      method: 'POST',
      headers: buildHeaders(token, { 'Content-Type': 'application/json' }),
      body: JSON.stringify({ project, quality, filename }),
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

export function buildAssetUrl(baseUrl, token, jobId, asset) {
  const base = `${normalizeColabUrl(baseUrl)}/api/jobs/${encodeURIComponent(jobId)}/${asset}`;
  const t = String(token || '').trim();
  return t ? `${base}?token=${encodeURIComponent(t)}` : base;
}
