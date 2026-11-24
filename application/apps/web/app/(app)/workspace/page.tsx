'use client';
import { useEffect, useState } from 'react';
import { apiGet, apiPost } from '@/lib/api';

export default function WorkspacePage() {
  const [me, setMe] = useState<any>(null);
  const [contact, setContact] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [displayName, setDisplayName] = useState('');
  const [linkHint, setLinkHint] = useState<string | null>(null);

  async function load() {
    try {
      const m = await apiGet('/me');
      const c = await apiGet('/workspace/contact');
      setMe(m); setContact(c); setDisplayName(m.display_name || '');
    } catch (e: any) { setErr(e.message); }
  }
  useEffect(() => { load(); }, []);

  async function saveProfile() {
    try {
      await apiPost('/me', { display_name: displayName });
      await load();
    } catch (e: any) { setErr(e.message); }
  }
  async function genLinkCode() {
    try {
      const r = await apiPost('/workspace/telegram-link-code');
      setLinkHint(r.hint + ` (code: ${r.code})`);
    } catch (e: any) { setErr(e.message); }
  }

  return (
    <div>
      <h1>Workspace</h1>
      {err && <div className="card error">{err}</div>}
      <div className="grid cols-2">
        <div className="card">
          <h2>Account</h2>
          <div className="stack">
            <div>
              <label>Display name</label>
              <input value={displayName} onChange={e => setDisplayName(e.target.value)} />
            </div>
            <div><button onClick={saveProfile}>Save profile</button></div>
            {me && <div className="muted">User ID: {me.id}</div>}
          </div>
        </div>
        <div className="card">
          <h2>Contact</h2>
          {contact ? (
            <div className="kv">
              <div>Telegram bot</div><div>{contact.telegram_bot}</div>
              <div>Telegram linked</div><div>{contact.telegram_linked ? 'Yes' : 'No'} {contact.telegram_username ? `(@${contact.telegram_username})` : ''}</div>
              <div>Agent email</div><div>{contact.agent_email || '(not assigned)'}</div>
            </div>
          ) : <div className="muted">Loading…</div>}
          <hr />
          <div className="row">
            <button onClick={genLinkCode}>Generate Telegram link code</button>
          </div>
          {linkHint && <p className="muted" style={{marginTop:8}}>{linkHint}</p>}
        </div>
      </div>
      <div className="card">
        <h2>Quick status</h2>
        {me ? (
          <div className="row">
            <span className={`badge ${me.telegram_linked ? 'ok' : 'off'}`}>Telegram {me.telegram_linked ? 'linked' : 'not linked'}</span>
            <span className={`badge ${me.connections_paused ? 'off' : 'ok'}`}>Connections {me.connections_paused ? 'paused' : 'active'}</span>
          </div>
        ) : <div className="muted">Loading…</div>}
      </div>
    </div>
  );
}
