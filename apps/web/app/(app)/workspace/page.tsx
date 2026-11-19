"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function Workspace() {
  const [contact, setContact] = useState<any>(null);
  useEffect(() => { api("/workspace/contact").then(setContact).catch(() => {}); }, []);

  function copy(v: string) { navigator.clipboard?.writeText(v); }

  return (
    <div>
      <h1 className="page-title">Contact</h1>
      <p className="page-sub">Ways to reach Basic Instinct directly</p>
      <hr className="hairline" />
      <div className="row">
        <div className="row-icon" style={{ color: "#229ED9" }}>✈</div>
        <div className="row-body">
          <div className="row-title">Telegram</div>
          <div className="row-sub">{contact?.telegram_bot || "not configured"}</div>
        </div>
        <div className="row-action">
          {contact?.telegram_bot && <button className="copy-btn" onClick={() => copy(contact.telegram_bot)}>Copy</button>}
          <span className="chevron"> ›</span>
        </div>
      </div>
      <div className="row">
        <div className="row-icon" style={{ color: "#2563eb" }}>✉</div>
        <div className="row-body">
          <div className="row-title">Email</div>
          <div className="row-sub">{contact?.agent_email || "not provisioned"}</div>
        </div>
        <div className="row-action">
          {contact?.agent_email && contact.agent_email !== "not provisioned" && <button className="copy-btn" onClick={() => copy(contact.agent_email)}>Copy</button>}
          <span className="chevron"> ›</span>
        </div>
      </div>
    </div>
  );
}
