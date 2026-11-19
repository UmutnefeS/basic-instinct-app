"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

export default function Login() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      await api("/auth/dev", { method: "POST", body: JSON.stringify({ name, phone }) });
      router.replace("/workspace");
    } catch (e: any) {
      setErr(e.message || "Login failed");
      setBusy(false);
    }
  }

  return (
    <div className="login-wrap">
      <div className="wordmark">Basic Instinct</div>
      <p className="muted" style={{ textAlign: "center" }}>Your personal agent. Sign in to open your workspace.</p>
      <form onSubmit={submit}>
        <div className="field">
          <label>Name</label>
          <input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Your name" />
        </div>
        <div className="field">
          <label>Phone</label>
          <input className="input" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+90 555 111 22 33" />
        </div>
        {err && <p style={{ color: "#a33" }}>{err}</p>}
        <button className="btn-primary" style={{ width: "100%" }} disabled={busy}>
          {busy ? "Signing in…" : "Continue"}
        </button>
      </form>
      <p className="muted" style={{ fontSize: 12, marginTop: 16, textAlign: "center" }}>
        Development login. Open-source Instinct-style project — not affiliated.
      </p>
    </div>
  );
}
