"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function Preferences() {
  const [me, setMe] = useState<any>(null);
  const [name, setName] = useState("");
  const [saved, setSaved] = useState(false);
  const [nonce, setNonce] = useState("");
  useEffect(() => { api("/me").then((m) => { setMe(m); setName(m.display_name); }).catch(() => {}); }, []);

  async function saveName() { await api("/me", { method: "PATCH", body: JSON.stringify({ display_name: name }) }); setSaved(true); setTimeout(() => setSaved(false), 1500); }

  async function linkTelegram() {
    // Re-login to mint a fresh nonce, then open the bot deep link.
    const res = await api("/auth/dev", { method: "POST", body: JSON.stringify({ name: me.display_name, phone: me.phone }) });
    const bot = (await api("/workspace/contact")).telegram_bot.replace("@", "");
    if (bot) window.open(`https://t.me/${bot}?start=${res.nonce}`, "_blank");
    else setNonce(res.nonce);
  }

  return (
    <div>
      <h1 className="page-title">Preferences</h1>
      <div className="section-head"><h2>Name</h2></div>
      <p className="muted" style={{ fontSize: 13 }}>The display name used across Basic Instinct</p>
      <div className="field" style={{ display: "flex", gap: 8 }}>
        <input className="input" value={name} onChange={(e) => setName(e.target.value)} />
        <button className="btn-secondary" onClick={saveName}>{saved ? "Saved" : "Save"}</button>
      </div>

      <div className="section-head"><h2>Sign-in methods</h2></div>
      <p className="muted" style={{ fontSize: 13 }}>The phone number you use to sign in</p>
      <div className="row"><div className="row-body"><div className="row-title">Phone</div><div className="row-sub">{me?.phone || "—"}</div></div><div className="row-action"><button className="btn-secondary" disabled>Change</button></div></div>

      <div className="section-head"><h2>Telegram</h2></div>
      <p className="muted" style={{ fontSize: 13 }}>The account you use to message your agent on Telegram. This does not change your sign-in number.</p>
      <div className="row"><div className="row-body"><div className="row-title">{me?.telegram_linked ? "Connected" : "Not linked"}</div><div className="row-sub">{me?.telegram_username ? "@" + me.telegram_username : ""}</div></div><div className="row-action"><button className="btn-secondary" onClick={linkTelegram}>{me?.telegram_linked ? "Change" : "Link"}</button></div></div>
      {nonce && <p className="muted" style={{ fontSize: 12 }}>Set TELEGRAM_BOT_USERNAME, then send /start {nonce} to your bot.</p>}
    </div>
  );
}
