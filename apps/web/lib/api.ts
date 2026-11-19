export const API_URL = process.env.NEXT_PUBLIC_API_URL || "";

export async function api(path: string, opts: RequestInit = {}) {
  const res = await fetch(API_URL + "/api" + path, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  if (!res.ok) {
    let detail = "";
    try { detail = (await res.json()).detail || ""; } catch {}
    throw new Error(detail || res.statusText);
  }
  return res.json();
}
