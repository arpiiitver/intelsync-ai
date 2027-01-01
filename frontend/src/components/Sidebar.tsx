import { useMutation } from '@tanstack/react-query';
import { Building2, LayoutDashboard, LogOut, ShieldCheck } from 'lucide-react';
import { NavLink } from 'react-router-dom';
import { useAuth } from '../context/auth';
import ThemeToggle from './ThemeToggle';
import { Brand, ErrorNote } from './ui';

export default function Sidebar() {
  const { user, logout } = useAuth();
  const signOut = useMutation({ mutationFn: logout });

  const items = [
    { to: '/dashboard', icon: LayoutDashboard, label: 'Dashboard', end: true },
    { to: '/dashboard/companies', icon: Building2, label: 'Companies', end: false },
    ...(user?.role === 'admin'
      ? [{ to: '/dashboard/admin', icon: ShieldCheck, label: 'Admin', end: false }]
      : []),
  ];

  return (
    <aside className="sidebar md:w-64 shrink-0 flex flex-col p-4 gap-4 md:gap-6">
      <div className="px-2 pt-1"><Brand light /></div>
      <nav aria-label="Main" className="md:flex-1 flex md:flex-col gap-1 overflow-x-auto">
        {items.map(({ to, icon: Icon, label, end }) => (
          <NavLink key={to} to={to} end={end} className="sidebar-nav-link whitespace-nowrap">
            <Icon size={16} className="mr-2.5 shrink-0" aria-hidden />
            {label}
          </NavLink>
        ))}
      </nav>
      <div
        className="pt-3 flex md:flex-col items-center md:items-stretch gap-3"
        style={{ borderTop: '1px solid var(--sidebar-border)' }}
      >
        <div className="flex-1 min-w-0 px-2">
          <p className="text-sm font-bold text-white truncate">{user?.name}</p>
          <p className="text-xs truncate" style={{ color: 'rgba(255,255,255,0.65)' }}>
            {user?.email} · {user?.role}
          </p>
        </div>
        <ErrorNote error={signOut.error} />
        <div className="flex items-center gap-1">
          <button
            type="button"
            disabled={signOut.isPending}
            onClick={() => signOut.mutate()}
            className="sidebar-nav-link flex-1 cursor-pointer whitespace-nowrap"
          >
            <LogOut size={16} className="mr-2.5" aria-hidden /> Sign out
          </button>
          <ThemeToggle />
        </div>
      </div>
    </aside>
  );
}
