'use client';
import { useEffect, useState } from 'react';
import { apiGet, apiPost } from '@/lib/api';

export default function TrustedPage() {
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [targetId, setTargetId] = useState('');
  const [targetPhone, setTargetPhone] = useState('');
  const [targetEmail, setTargetEmail] = useState('');

  async function load() {
    try {
      setData(await apiGet('/trusted'));
      setErr(null);
    } catch (e: any) {
      setErr(e.message);
    }
  }
  useEffect(() => { load(); }, []);

  async function act(path: string, body: any, okMsg?: string) {
    setErr(null); setMsg(null);
    try {
      await apiPost(path, body);
      if (okMsg) setMsg(okMsg);
      await load();
    } catch (e: any) { setErr(e.message); }
  }

  async function requestTrust() {
    const body: any = {};
    if (targetId.trim()) body.to_user_id = targetId.trim();
    else if (targetPhone.trim()) body.to_phone = targetPhone.trim();
    else if (targetEmail.trim()) body.to_email = targetEmail.trim();
    else { setErr('Provide user id, phone, or email'); return; }
    await act('/trusted/request', body, 'Trust request sent/updated');
    setTargetId(''); setTargetPhone(''); setTargetEmail('');
  }

  if (!data) return <div><h1>Trusted</h1><div className="card muted">Loading…</div></div>;

  const LinkRow = ({ r }: { r: any }) => (
    <div className="card" style={{ marginBottom: 8 }}>
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <div>
          <strong>{r.other?.display_name || r.other?.id || 'Unknown'}</strong>
          <div className="muted" style={{ fontSize: 13 }}>
            {r.direction} · status: {r.status} {r.other?.agent_email ? `· ${r.other.agent_email}` : ''}
          </div>
        </div>
        <div className="row">
          {r.status === 'pending' && r.direction === 'incoming' && (
            <button onClick={() => act('/trusted/accept', { link_id: r.id }, 'Accepted')}>Accept</button>
          )}
          {r.status !== 'blocked' && (
            <button className="secondary" onClick={() => act('/trusted/block', { link_id: r.id }, 'Blocked')}>Block</button>
          )}
          {r.status === 'active' && (
            <button className="secondary" onClick={() => act('/trusted/pause', { link_id: r.id }, 'Toggled pause')}>Pause</button>
          )}
          {r.status === 'paused' && (
            <button className="secondary" onClick={() => act('/trusted/pause', { link_id: r.id }, 'Resumed')}>Resume</button>
          )}
        </div>
      </div>
    </div>
  );

  return (
    <div>
      <h1>Trusted</h1>
      {err && <div className="card error">{err}</div>}
      {msg && <div className="card success">{msg}</div>}

      <div className="card">
        <h2>Connections</h2>
        <div className="row" style={{ marginBottom: 8 }}>
          <span className={`badge ${data.connections_paused ? 'off' : 'ok'}`}>Global: {data.connections_paused ? 'paused' : 'active'}</span>
          <button className="secondary" onClick={() => act('/trusted/pause', { link_id: 'global' }, 'Toggled global pause')}>Toggle global pause</button>
        </div>
      </div>

      <div className="grid cols-3">
        <div>
          <h2>Requests</h2>
          {(data.requests || []).length === 0 ? <div className="card muted">No incoming requests.</div> : (data.requests || []).map((r: any) => <LinkRow key={r.id} r={r} />)}
        </div>
        <div>
          <h2>Trusted people</h2>
          {(data.trusted_people || []).length === 0 ? <div className="card muted">No active trusted links.</div> : (data.trusted_people || []).map((r: any) => <LinkRow key={r.id} r={r} />)}
        </div>
        <div>
          <h2>Blocked</h2>
          {(data.blocked || []).length === 0 ? <div className="card muted">No blocked links.</div> : (data.blocked || []).map((r: any) => <LinkRow key={r.id} r={r} />)}
        </div>
      </div>

      <div className="card">
        <h2>Request a trusted link</h2>
        <div className="grid cols-3">
          <div><label>Target user ID</label><input value={targetId} onChange={e => setTargetId(e.target.value)} /></div>
          <div><label>Target phone</label><input value={targetPhone} onChange={e => setTargetPhone(e.target.value)} /></div>
          <div><label>Target agent email</label><input value={targetEmail} onChange={e => setTargetEmail(e.target.value)} placeholder="name@mail.domain" /></div>
        </div>
        <div style={{ marginTop: 8 }}><button onClick={requestTrust}>Send request</button></div>
      </div>

      <div className="card">
        <h2>All connections</h2>
        {(data.connections || []).length === 0 ? <div className="muted">None.</div> : (data.connections || []).map((r: any) => <LinkRow key={r.id} r={r} />)}
      </div>
    </div>
  );
}
