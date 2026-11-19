"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function Connectors() {
  const [rows, setRows] = useState<any[]>([]);
  const [msg, setMsg] = useState("");
  function load() { api("/connectors").then((d) => setRows(d.connectors)).catch(() => {}); }
  useEffect(load, []);

  async function addGoogle() {
    setMsg("");
    try {
      const res = await api("/connectors/google/start", { method: "POST" });
      window.location.href = res.auth_url;
    } catch (e: any) { setMsg(e.message); }
  }
  async function disconnect(id: string) { await api("/connectors/" + id + "/disconnect", { method: "POST" }); load(); }

  return (
    <div>
      <h1 className="page-title">Connectors</h1>
      <p className="page-sub">Tools your agent can use</p>
      {msg && <p style={{ color: "#a33" }}>{msg}</p>}
      <hr className="hairline" />
      {rows.map((c) => (
        <div className="row" key={c.provider}>
          <div className="row-body">
            <div className="row-title">{c.name}</div>
            <div className="row-sub">{c.connected ? c.account_email : c.subtitle}</div>
          </div>
          <div className="row-action">
            {c.provider === "google" ? (
              c.connected
                ? <button className="btn-secondary" onClick={() => disconnect(c.id)}>Disconnect</button>
                : <button className="btn-primary" onClick={addGoogle}>Add account</button>
            ) : (
              <button className="btn-secondary" disabled title="Coming">Connect</button>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
