"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Item = { id: string; kind: string; label: string; meta: any };

const SECTIONS = [
  { kind: "login", title: "Logins", empty: "No logins saved" },
  { kind: "card", title: "Cards", empty: "No cards saved" },
  { kind: "personal", title: "Personal info", empty: "No personal info saved" },
];

export default function Vault() {
  const [items, setItems] = useState<Item[]>([]);
  const [modal, setModal] = useState<string | null>(null);
  const [agentOpen, setAgentOpen] = useState(true);

  function load() { api("/vault").then((d) => setItems(d.items)).catch(() => {}); }
  useEffect(load, []);

  async function remove(id: string) { await api("/vault/" + id, { method: "DELETE" }); load(); }

  const agentItems = items.filter((i) => i.kind === "agent");

  return (
    <div>
      <h1 className="page-title">Vault</h1>
      <p className="page-sub">Encrypted. Your agent only sees labels and handles.</p>
      {SECTIONS.map((s) => {
        const rows = items.filter((i) => i.kind === s.kind);
        return (
          <div key={s.kind}>
            <div className="section-head">
              <h2>{s.title}</h2>
              <button className="plus" onClick={() => setModal(s.kind)}>+</button>
            </div>
            {rows.length === 0 ? <div className="empty">{s.empty}</div> : rows.map((i) => (
              <div className="row" key={i.id}>
                <div className="row-body">
                  <div className="row-title">{i.label}</div>
                  <div className="row-sub">{i.meta?.username || i.meta?.url || (i.meta?.last4 ? "•••• " + i.meta.last4 : "")}</div>
                </div>
                <div className="row-action"><button className="copy-btn" onClick={() => remove(i.id)}>Delete</button></div>
              </div>
            ))}
          </div>
        );
      })}
      <div className="section-head">
        <h2>Agent items ({agentItems.length})</h2>
        <button className="plus" onClick={() => setModal("agent")}>+</button>
      </div>
      <p className="muted" style={{ fontSize: 13 }}>Accounts and other items used by your agent. They stay in your vault and remain under your control.</p>
      {agentOpen && agentItems.map((i) => (
        <div className="row" key={i.id}>
          <div className="row-body"><div className="row-title">{i.label}</div></div>
          <div className="row-action"><button className="copy-btn" onClick={() => remove(i.id)}>Delete</button></div>
        </div>
      ))}
      {modal && <VaultModal kind={modal} onClose={() => setModal(null)} onSaved={() => { setModal(null); load(); }} />}
    </div>
  );
}

function VaultModal({ kind, onClose, onSaved }: { kind: string; onClose: () => void; onSaved: () => void }) {
  const [label, setLabel] = useState("");
  const [data, setData] = useState<any>({});
  const [err, setErr] = useState("");
  const set = (k: string, v: string) => setData((d: any) => ({ ...d, [k]: v }));

  async function save() {
    setErr("");
    try {
      await api("/vault", { method: "POST", body: JSON.stringify({ kind, label, data }) });
      onSaved();
    } catch (e: any) { setErr(e.message); }
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2>Add {kind}</h2>
        <div className="field"><label>Label</label><input className="input" value={label} onChange={(e) => setLabel(e.target.value)} /></div>
        {kind === "login" && (<>
          <div className="field"><label>URL</label><input className="input" onChange={(e) => set("url", e.target.value)} /></div>
          <div className="field"><label>Username</label><input className="input" onChange={(e) => set("username", e.target.value)} /></div>
          <div className="field"><label>Password</label><input className="input" type="password" onChange={(e) => set("password", e.target.value)} /></div>
        </>)}
        {kind === "card" && (<>
          <div className="field"><label>Holder</label><input className="input" onChange={(e) => set("holder", e.target.value)} /></div>
          <div className="field"><label>Number</label><input className="input" onChange={(e) => set("number", e.target.value)} /></div>
          <div className="field" style={{ display: "flex", gap: 8 }}>
            <input className="input" placeholder="MM" onChange={(e) => set("exp_month", e.target.value)} />
            <input className="input" placeholder="YY" onChange={(e) => set("exp_year", e.target.value)} />
            <input className="input" placeholder="CVC" onChange={(e) => set("cvc", e.target.value)} />
          </div>
        </>)}
        {kind === "personal" && (<>
          <div className="field"><label>Kind</label>
            <select className="input" onChange={(e) => set("kind", e.target.value)}>
              <option value="name">Name</option><option value="address">Address</option><option value="phone">Phone</option><option value="note">Note</option>
            </select>
          </div>
          <div className="field"><label>Value</label><input className="input" onChange={(e) => set("value", e.target.value)} /></div>
        </>)}
        {kind === "agent" && (<>
          <div className="field"><label>Value</label><input className="input" onChange={(e) => set("value", e.target.value)} /></div>
        </>)}
        {err && <p style={{ color: "#a33" }}>{err}</p>}
        <button className="btn-primary" onClick={save} disabled={!label}>Save</button>
      </div>
    </div>
  );
}
