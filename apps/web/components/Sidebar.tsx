"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import InviteModal from "./InviteModal";

export default function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const [me, setMe] = useState<any>(null);
  const [inviteOpen, setInviteOpen] = useState(false);

  useEffect(() => {
    api("/me").then(setMe).catch(() => router.replace("/login"));
  }, [router]);

  async function logout() {
    await api("/auth/logout", { method: "POST" });
    router.replace("/login");
  }

  const links = [
    ["/workspace", "Workspace"],
    ["/vault", "Vault"],
    ["/connectors", "Connectors"],
    ["/trusted", "Trusted people"],
    ["/preferences", "Preferences"],
  ];

  return (
    <aside className="sidebar">
      <div className="wordmark">Basic Instinct</div>
      <nav className="nav">
        {links.map(([href, label]) => (
          <Link key={href} href={href} className={pathname.startsWith(href) ? "active" : ""}>{label}</Link>
        ))}
        <button className="action" onClick={() => setInviteOpen(true)}>Invite a friend</button>
        <button className="action" onClick={logout}>Log out</button>
      </nav>
      <div className="sidebar-footer">
        <div>{me?.display_name || ""}</div>
        <div>{me?.telegram_username ? "@" + me.telegram_username : me?.phone || ""}</div>
      </div>
      {inviteOpen && <InviteModal onClose={() => setInviteOpen(false)} />}
    </aside>
  );
}
