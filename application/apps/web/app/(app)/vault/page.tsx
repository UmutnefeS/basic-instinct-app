'use client';
import { useEffect, useState } from 'react';
import { apiGet, apiPost, apiPut, apiDelete } from '@/lib/api';

const SECTIONS = ['logins', 'cards', 'personal', 'agent'] as const;

export default function VaultPage() {
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [section, setSection] = useState<string>('logins');
  const [label, setLabel] = useState('');
  const [secret, setSecret] = useState('');
  const [meta, setMeta] = useState('{\n  \n}');

  async function load() {
    try { setData(await apiGet('/vault')); setErr(null); } catch (e: any) { setErr(e.message); }
  }
  useEffect(() => { load(); }, []);

  async function createItem() {
    try {
      let metaObj = {};
      try { metaObj = meta.trim() ? JSON.parse(meta) : {}; } catch { throw new Error('Meta must be valid JSON'); }
      await apiPost('/vault', { section, label, secret, meta: metaObj });
      setLabel(''); setSecret('');
      await load();
    } catch (e: any) { setErr(e.message); }
  }
  async function remove(id: string) {
    try { await apiDelete(`/vault/${id}`); await load(); } catch (e: any) { setErr(e.message); }
  }

  return (
    <div>
      <h1>Vault</h1>
      <p className="muted">Sections: logins, cards, personal, agent. Secrets are encrypted at rest and never shown in GET responses.</p>
      {err && <div className="card error">{err}</div>}

      <div className="card">
        <h2>Add item</h2>
        <div className="grid cols-2">
          <div className="stack">
            <label>Section</label>
            <select value={section} onChange={e => setSection(e.target.value)}>
              {SECTIONS.map(s => <option key={s} value={s}>{s}</option>)}
            </select>
            <label>Label</label>
            <input value={label} onChange={e => setLabel(e.target.value)} placeholder="e.g. GitHub login" />
            <label>Secret (stored encrypted, never returned)</label>
            <textarea value={secret} onChange={e => setSecret(e.target.value)} placeholder="password, token, card number, etc." />
          </div>
          <div className="stack">
            <label>Metadata (JSON, non-secret, visible)</label>
            <textarea value={meta} onChange={e => setMeta(e.target.value)} style={{minHeight: 220}} />
            <div><button onClick={createItem}>Save item</button></div>
          </div>
        </div>
      </div>

      {data ? SECTIONS.map(sec => (
        <div className="card" key={sec}>
          <h2>{sec} <span className="muted">({(data.sections?.[sec] || []).length})</span></h2>
          {(data.sections?.[sec] || []).length === 0 ? <div className="muted">No items.</div> : (
            <div className="stack">
              {(data.sections[sec] || []).map((it: any) => (
                <div key={it.id} className="card" style={{marginBottom:0}}>
                  <div className="row" style={{justifyContent:'space-between'}}>
                    <div>
                      <strong>{it.label || '(untitled)'}</strong>{' '}
                      <span className="badge">{it.has_secret ? 'secret stored' : 'no secret'}</span>
                    </div>
                    <button className="secondary" onClick={() => remove(it.id)}>Delete</button>
                  </div>
                  <div className="muted" style={{marginTop:6}}>ID: {it.id}</div>
                  <pre style={{whiteSpace:'pre-wrap', margin:'8px 0 0 0', color:'#cfd6e6'}}>{JSON.stringify(it.meta || {}, null, 2)}</pre>
                </div>
              ))}
            </div>
          )}
        </div>
      )) : <div className="card muted">Loading…</div>}
    </div>
  );
}
