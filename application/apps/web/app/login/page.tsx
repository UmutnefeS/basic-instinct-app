'use client';
import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { apiPost } from '@/lib/api';

export default function LoginPage() {
  const router = useRouter();
  const [phone, setPhone] = useState('');
  const [code, setCode] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function requestCode() {
    setErr(null); setMsg(null); setLoading(true);
    try {
      await apiPost('/auth/request-code', { phone });
      setMsg('Kod bağlı Telegram hesabınıza gönderildi. 5 dakika içinde girin.');
    } catch (e: any) { setErr(e.message); } finally { setLoading(false); }
  }
  async function verify() {
    setErr(null); setMsg(null); setLoading(true);
    try {
      await apiPost('/auth/verify', { phone, code });
      const next = new URLSearchParams(window.location.search).get('next');
      if (next && /^\/api\/apps\/job-[0-9a-f]{8}$/.test(next)) { window.location.assign(next); }
      else { router.push('/workspace'); }
    } catch (e: any) { setErr(e.message); } finally { setLoading(false); }
  }
  async function devLogin() {
    setErr(null); setMsg(null); setLoading(true);
    try {
      await apiPost('/auth/dev-login', { name: 'Dev User' });
      router.push('/workspace');
    } catch (e: any) { setErr(e.message); } finally { setLoading(false); }
  }

  return (
    <div className="main" style={{ maxWidth: 520, margin: '40px auto' }}>
      <h1>Basic Instinct</h1>
      <div className="card">
        <h2>Giriş yap</h2>
        <p className="muted">Yalnız hesap sahibine açık. Tek kullanımlık kod bağlı Telegram hesabınıza gönderilir.</p>
        <div className="stack">
          <div>
            <label>Telefon</label>
            <input value={phone} onChange={e => setPhone(e.target.value)} placeholder="+15551234567" />
          </div>
          <div className="row">
            <button onClick={requestCode} disabled={loading || !phone}>Kod gönder</button>
          </div>
          <div>
            <label>Kod</label>
            <input value={code} onChange={e => setCode(e.target.value)} placeholder="8 haneli kod" />
          </div>
          <div className="row">
            <button onClick={verify} disabled={loading || !phone || !code}>Doğrula ve gir</button>
          </div>
          {msg && <div className="success">{msg}</div>}
          {err && <div className="error">{err}</div>}
        </div>
      </div>
    </div>
  );
}
