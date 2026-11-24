'use client';
import { useEffect, useState } from 'react';
import { apiGet, apiPost } from '@/lib/api';

export default function PreferencesPage() {
  const [me, setMe] = useState<any>(null);
  const [invites, setInvites] = useState<any[]>([]);
  const [slug, setSlug] = useState('');
  const [cap, setCap] = useState(1);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  async function load() {
    try {
      const [m, inv] = await Promise.all([apiGet('/me'), apiGet('/invites')]);
      setMe(m);
      setInvites(inv.invites || []);
      setErr(null);
    } catch (e: any) {
      setErr(e.message);
    }
  }
  useEffect(() => { load(); }, []);

  async function toggleGlobalPause() {
    setErr(null); setMsg(null);
    try {
      await apiPost('/trusted/pause', { link_id: 'global' });
      setMsg('Toggled global connection pause');
      await load();
    } catch (e: any) { setErr(e.message); }
  }

  async function createInvite() {
    setErr(null); setMsg(null);
    try {
      const res = await apiPost('/invites', { slug, cap: Number(cap) });
      setMsg(`Invite created: ${res.invite?.url || slug}`);
      setSlug('');
      await load();
    } catch (e: any) { setErr(e.message); }
  }

  return (
    <div>
      <h1>Preferences</h1>
      {err && <div className="card error">{err}</div>}
      {msg && <div className="card success">{msg}</div>}

      <div className="card">
        <h2>Connections</h2>
        <p className="muted">Global pause blocks agent-to-agent delivery in both directions as enforced server-side.</p>
        <div className="row">
          <span className={`badge ${me?.connections_paused ? 'off' : 'ok'}`}>{me?.connections_paused ? 'Paused' : 'Active'}</span>
          <button onClick={toggleGlobalPause}>{me?.connections_paused ? 'Resume connections' : 'Pause connections'}</button>
        </div>
      </div>

      <div className="card">
        <h2>Invites</h2>
        <p className="muted">Create shareable invite links (<code>/join/[slug]</code>). Slug must match <code>[a-z0-9-]&#123;8,64&#125;</code>.</p>
        <div className="grid cols-3">
          <div style={{ gridColumn: 'span 2' }}>
            <label>Slug</label>
            <input value={slug} onChange={(e) => setSlug(e.target.value)} placeholder="my-friends-invite-01" />
          </div>
          <div>
            <label>Cap</label>
            <input type="number" min={1} max={1000} value={cap} onChange={(e) => setCap(parseInt(e.target.value || '1', 10))} />
          </div>
        </div>
        <div style={{ marginTop: 8 }}><button onClick={createInvite} disabled={!slug.trim()}>Create invite</button></div>

        <hr />
        <h3>Existing invites</h3>
        {invites.length === 0 ? <div className="muted">No invites yet.</div> : (
          <div className="stack">
            {invites.map((inv) => (
              <div key={inv.id} className="card" style={{ marginBottom: 0 }}>
                <div className="row" style={{ justifyContent: 'space-between' }}>
                  <div>
                    <strong>{inv.slug}</strong>
                    <div className="muted">Used {inv.used}/{inv.cap}</div>
                  </div>
                  <a href={inv.url} target="_blank" rel="noreferrer">Open link</a>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
