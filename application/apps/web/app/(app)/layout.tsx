'use client';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { apiPost } from '@/lib/api';

const items = [
  { href: '/workspace', label: 'Workspace' },
  { href: '/vault', label: 'Vault' },
  { href: '/connectors', label: 'Connectors' },
  { href: '/trusted', label: 'Trusted' },
  { href: '/preferences', label: 'Preferences' },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  async function logout() {
    try { await apiPost('/auth/logout'); } catch {}
    router.push('/login');
  }
  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">Basic Instinct</div>
        <nav className="nav">
          {items.map(i => <Link key={i.href} href={i.href}>{i.label}</Link>)}
        </nav>
        <hr />
        <button className="secondary" onClick={logout} style={{ width: '100%' }}>Log out</button>
      </aside>
      <main className="main">{children}</main>
    </div>
  );
}
