"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function InviteModal({ onClose }: { onClose: () => void }) {
  const [slug, setSlug] = useState("");
  const [info, setInfo] = useState<any>(null);
  const [created, setCreated] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => { api("/invites").then(setInfo).catch(() => {}); }, []);

  async function create() {
    setErr("");
    try {
      const res = await api("/invites", { method: "POST", body: JSON.stringify({ slug: slug || null }) });
      setCreated(res.url);
      api("/invites").then(setInfo);
    } catch (e: any) { setErr(e.message); }
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2>Invite a friend</h2>
        <p className="muted">Share a link. Same link for more than one friend. {info ? `${info.used} of ${info.cap} invites used.` : ""} Invites count when someone joins.</p>
        {!created ? (
          <>
            <div className="field">
              <label>Link name (optional)</label>
              <input className="input" value={slug} onChange={(e) => setSlug(e.target.value)} placeholder="friends-of-basic-instinct" />
              <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>8–64 lowercase letters, numbers, or hyphens</div>
            </div>
            {err && <p style={{ color: "#a33" }}>{err}</p>}
            <button className="btn-primary" onClick={create}>Create invite link</button>
          </>
        ) : (
          <>
            <div className="field">
              <input className="input" readOnly value={created} />
            </div>
            <button className="btn-primary" onClick={onClose}>Done</button>
          </>
        )}
      </div>
    </div>
  );
}
