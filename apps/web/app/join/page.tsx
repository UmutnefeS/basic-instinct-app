"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

export default function Join() {
  const router = useRouter();
  const [info, setInfo] = useState<any>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    const slug = window.location.pathname.split("/join/")[1]?.replace(/\/$/, "");
    if (!slug) { setErr("Invalid invite link."); return; }
    api("/join/" + slug).then(setInfo).catch((e) => setErr(e.message));
  }, []);

  return (
    <div className="login-wrap">
      <div className="wordmark">Basic Instinct</div>
      {err ? <p style={{ color: "#a33", textAlign: "center" }}>{err}</p> : info ? (
        <>
          <p style={{ textAlign: "center" }}><strong>{info.invited_by}</strong> invited you to Basic Instinct.</p>
          <button className="btn-primary" style={{ width: "100%" }} onClick={() => router.push("/login")}>Join now</button>
        </>
      ) : <p className="muted" style={{ textAlign: "center" }}>Loading…</p>}
    </div>
  );
}
