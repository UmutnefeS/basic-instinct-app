'use client';
import { useEffect, useState } from 'react';
import { API_BASE, apiGet, apiPost } from '@/lib/api';

export default function ConnectorsPage() {
  const [rows, setRows] = useState<any[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [tokenProvider, setTokenProvider] = useState<string | null>(null);
  const [tokenValue, setTokenValue] = useState('');

  async function load() {
    try {
      const data = await apiGet('/connectors');
      setRows(data.connectors || []);
      setErr(null);
    } catch (e: any) {
      setErr(e.message);
    }
  }

  useEffect(() => {
    load();
    if (typeof window !== 'undefined') {
      const p = new URLSearchParams(window.location.search);
      const connected = p.get('connected');
      const error = p.get('error');
      if (connected) setMsg(`Connected: ${connected}`);
      if (error) setErr(`Connection error: ${error}`);
    }
  }, []);

  async function connect(provider: string) {
    setErr(null); setMsg(null);
    try {
      const res = await fetch(`${API_BASE}/connectors/${provider}/start`, { credentials: 'include' });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data.auth_url) {
        window.location.href = data.auth_url;
        return;
      }
      if (res.status === 501 && data.error === 'missing_env') {
        setErr(`${provider}: missing env vars: ${(data.missing || []).join(', ')}`);
        return;
      }
      if (res.status === 501 && (data.error === 'oauth_not_available' || data.message)) {
        setTokenProvider(provider);
        return;
      }
      setErr(data?.error || data?.detail || `Connect failed (${res.status})`);
    } catch (e: any) {
      setErr(e.message);
    }
  }

  async function disconnect(provider: string) {
    setErr(null); setMsg(null);
    try {
      await apiPost(`/connectors/${provider}/disconnect`, {});
      setMsg(`Disconnected ${provider}`);
      await load();
    } catch (e: any) { setErr(e.message); }
  }

  async function submitToken() {
    if (!tokenProvider) return;
    setErr(null); setMsg(null);
    try {
      await apiPost(`/connectors/${tokenProvider}/connect-token`, { token: tokenValue, meta: {} });
      setMsg(`Connected ${tokenProvider} via token`);
      setTokenProvider(null);
      setTokenValue('');
      await load();
    } catch (e: any) { setErr(e.message); }
  }

  return (
    <div>
      <h1>Connectors</h1>
      <p className="muted">All connectors are listed even when env vars are missing. Clicking Connect returns missing-env details (501) if not configured.</p>
      {err && <div className="card error">{err}</div>}
      {msg && <div className="card success">{msg}</div>}

      <div className="grid">
        {rows.map((c) => (
          <div key={c.provider} className="card">
            <div className="row" style={{ justifyContent: 'space-between', alignItems: 'flex-start' }}>
              <div>
                <h2 style={{ marginBottom: 4 }}>{c.name}</h2>
                <div className="muted" style={{ marginBottom: 8 }}>{c.subtitle}</div>
                <div className="row">
                  <span className={`badge ${c.connected ? 'ok' : 'off'}`}>{c.status}</span>
                  {c.missing_env?.length ? <span className="badge off">missing env</span> : <span className="badge ok">env ready</span>}
                </div>
                {c.missing_env?.length ? (
                  <div className="muted" style={{ marginTop: 8, fontSize: 13 }}>Missing: {c.missing_env.join(', ')}</div>
                ) : null}
              </div>
              <div className="row">
                <button onClick={() => connect(c.provider)}>Connect</button>
                {c.connected ? <button className="secondary" onClick={() => disconnect(c.provider)}>Disconnect</button> : null}
              </div>
            </div>
          </div>
        ))}
        {!rows.length && <div className="card muted">Loading…</div>}
      </div>

      {tokenProvider && (
        <div className="card" style={{ marginTop: 16 }}>
          <h2>Connect {tokenProvider} with token</h2>
          <p className="muted">OAuth may be unavailable for this connector; provide an API key/PAT if supported.</p>
          <input value={tokenValue} onChange={(e) => setTokenValue(e.target.value)} placeholder="Paste token/API key" />
          <div className="row" style={{ marginTop: 8 }}>
            <button onClick={submitToken} disabled={!tokenValue.trim()}>Save token</button>
            <button className="secondary" onClick={() => { setTokenProvider(null); setTokenValue(''); }}>Cancel</button>
          </div>
        </div>
      )}
    </div>
  );
}
