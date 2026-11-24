export const API_BASE = '/api';

export async function api(path: string, opts: RequestInit = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    credentials: 'include',
    ...opts,
    headers: {
      'Content-Type': 'application/json',
      ...(opts.headers || {}),
    },
  });
  const text = await res.text();
  let data: any = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = { raw: text }; }
  if (!res.ok) {
    const msg = data?.detail || data?.error || data?.message || res.statusText;
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
  }
  return data;
}

export async function apiGet(path: string) {
  return api(path, { method: 'GET' });
}

export async function apiPost(path: string, body?: any) {
  return api(path, { method: 'POST', body: body ? JSON.stringify(body) : undefined });
}

export async function apiPut(path: string, body?: any) {
  return api(path, { method: 'PUT', body: body ? JSON.stringify(body) : undefined });
}

export async function apiDelete(path: string) {
  return api(path, { method: 'DELETE' });
}
