"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function Trusted() {
  const [data, setData] = useState<any>(null);
  const [handle, setHandle] = useState("");
  function load() { api("/trusted").then(setData).catch(() => {}); }
  useEffect(load, []);

  async function request() { if (!handle) return; await api("/trusted/request", { method: "POST", body: JSON.stringify({ handle }) }); setHandle(""); load(); }
  async function act(id: string, action: string) { await api("/trusted/" + id + "/" + action, { method: "POST" }); load(); }
  async function pause() { await api("/trusted/pause", { method: "POST", body: JSON.stringify({ paused: !data.connections_paused }) }); load(); }

  return (
    <div>
      <h1 className="page-title">Trusted people</h1>
      <div className="section-head"><h2>Requests</h2></div>
      <p className="muted" style={{ fontSize: 13 }}>People asking to connect their agent to yours</p>
      {data?.requests?.length ? data.requests.map((r: any) => (
        <div className="row" key={r.id}><div className="row-body"><div className="row-title">{r.handle}</div></div>
          <div className="row-action"><button className="btn-secondary" onClick={() => act(r.id, "accept")}>Accept</button> <button className="copy-btn" onClick={() => act(r.id, "block")}>Block</button></div></div>
      )) : <div className="empty">No pending requests</div>}
      <div className="field" style={{ display: "flex", gap: 8, marginTop: 8 }}>
        <input className="input" placeholder="Add by name" value={handle} onChange={(e) => setHandle(e.target.value)} />
        <button className="btn-secondary" onClick={request}>Request</button>
      </div>

      <div className="section-head"><h2>Trusted people</h2></div>
      <p className="muted" style={{ fontSize: 13 }}>Their agent can reach yours</p>
      {data?.trusted?.length ? data.trusted.map((r: any) => (
        <div className="row" key={r.id}><div className="row-body"><div className="row-title">{r.handle}</div></div>
          <div className="row-action"><button className="copy-btn" onClick={() => act(r.id, "block")}>Block</button></div></div>
      )) : <div className="empty">No trusted people yet</div>}

      <div className="section-head"><h2>Blocked</h2></div>
      {data?.blocked?.length ? data.blocked.map((r: any) => (
        <div className="row" key={r.id}><div className="row-body"><div className="row-title">{r.handle}</div></div></div>
      )) : <div className="empty">No blocked people</div>}

      <hr className="hairline" />
      <div className="section-head"><h2>Connections</h2></div>
      <p className="muted" style={{ fontSize: 13 }}>Whether other agents can reach yours. {data?.connections_paused ? "Connections paused." : "Connections active."} Your agent can exchange messages with the agents of the people you trust.</p>
      <button className="btn-secondary" onClick={pause}>{data?.connections_paused ? "Resume connections" : "Pause connections"}</button>
    </div>
  );
}
