'use client';
import { useEffect, useState } from 'react';
import { apiGet, apiPost } from '@/lib/api';
import Link from 'next/link';

export default function JoinPage({ params }: { params: { slug: string } }) {
  const slug = params.slug;
  const [info, setInfo] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [displayName, setDisplayName] = useState('');

  useEffect(() => {
    (async () => {
      try {
        const data = await apiGet(`/invites/${encodeURIComponent(slug)}`);
        setInfo(data);
      } catch (e: any) { setErr(e.message); }
    })();
  }, [slug]);

  async function join() {
    setErr(null); setMsg(null);
    try {
      const res = await apiPost(`/join/${encodeURIComponent(slug)}`, { display_name: displayName || undefined });
      setMsg(`Joined. Used ${res.used}/${res.cap}. Continue to login.`);
    } catch (e: any) { setErr(e.message); }
  }

  return (
    <div className="main" style={{ maxWidth: 720, margin: '40px auto' }}>
      <h1>Join Basic Instinct</h1>
      {err && <div className="card error">{err}</div>}
      {msg && <div className="card success">{msg} <Link href="/login">Go to login</Link></div>}
      <div className="card">
        {!info ? <div className="muted">Loading invite…</div> : (
          <>
            <p><strong>Invite:</strong> {info.slug}</p>
            <p><strong>Host:</strong> {info.owner_name}</p>
            <p><strong>Usage:</strong> {info.used}/{info.cap} {info.available ? '(available)' : '(exhausted)'}</p>
            <div style={{ maxWidth: 420 }}>
              <label>Display name (optional)</label>
              <input value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
            </div>
            <div style={{ marginTop: 10 }}>
              <button onClick={join} disabled={!info.available}>Join</button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
