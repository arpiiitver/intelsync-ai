import { useMutation, useQuery } from '@tanstack/react-query';
import { BellRing, Building2, LayoutDashboard, ListChecks, LogOut, Plus, Settings } from 'lucide-react';
import { useEffect } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../context/auth';
import { api, type System } from '../lib/api';
import { useStats } from '../lib/queries';
import ErrorBoundary from './ErrorBoundary';
import ThemeToggle from './ThemeToggle';
import { Brand, ErrorNote } from './ui';

export default function Layout() {
  const { user, logout } = useAuth();
  const signOut = useMutation({ mutationFn: logout });
  const stats = useStats();
  const system = useQuery({
    queryKey: ['system'],
    queryFn: () => api<System>('/system'),
    refetchInterval: 60_000,
  });
  const { pathname } = useLocation();
  useEffect(() => {
    // The braces matter: newer browsers return a promise here, which React would take for a clean-up.
    window.scrollTo({ top: 0, behavior: 'instant' });
  }, [pathname]);
  const editor = user?.role !== 'viewer';

  const items = [
    { to: '/dashboard', icon: LayoutDashboard, label: 'Overview', end: true, badge: 0 },
    { to: '/dashboard/companies', icon: Building2, label: 'Companies', end: false, badge: 0 },
    ...(editor ? [{ to: '/dashboard/add', icon: Plus, label: 'Add', end: false, badge: 0 }] : []),
    {
      to: '/dashboard/reviews', icon: ListChecks, label: 'Review', end: false,
      badge: stats.data?.pending_reviews ?? 0,
    },
    {
      to: '/dashboard/alerts', icon: BellRing, label: 'Alerts', end: false,
      badge: stats.data?.open_alerts ?? 0,
    },
    ...(user?.role === 'admin'
      ? [{ to: '/dashboard/admin', icon: Settings, label: 'Admin', end: false, badge: 0 }]
      : []),
  ];

  return (
    <div className="app-shell md:grid md:grid-cols-[15rem_minmax(0,1fr)] min-h-dvh">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:m-3 btn btn-primary">
        Skip to content
      </a>
      <aside className="no-print bg-night text-white/75 md:sticky md:top-0 md:h-dvh flex md:flex-col items-center md:items-stretch justify-between md:justify-start gap-4 px-4 py-3 md:py-6">
        <div className="md:px-2"><Brand light /></div>
        <nav
          aria-label="Main"
          className="fixed md:static inset-x-0 bottom-0 z-30 md:flex-1 flex md:flex-col md:gap-0.5 md:mt-6 bg-night border-t border-white/10 md:border-0 pb-[env(safe-area-inset-bottom)] md:pb-0"
        >
          {items.map(({ to, icon: Icon, label, end, badge }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `relative flex flex-col md:flex-row flex-1 md:flex-none items-center gap-1 md:gap-3 px-1 md:px-3 py-2 md:py-2.5 rounded-lg text-[0.6875rem] md:text-sm font-semibold transition-colors duration-150 ${
                  isActive ? 'text-white md:bg-white/10' : 'hover:text-white'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <Icon size={18} aria-hidden className={isActive ? 'text-saffron' : ''} />
                  {label}
                  {badge > 0 && (
                    <span className="absolute md:static left-1/2 top-0.5 max-md:ml-1.5 md:ml-auto min-w-4 md:min-w-5 px-1 md:px-1.5 rounded-full bg-saffron text-[#2b1a00] text-[0.6875rem] leading-4 md:leading-5 font-bold text-center tabular-nums">
                      {badge > 99 ? '99+' : badge}
                      <span className="sr-only"> waiting</span>
                    </span>
                  )}
                </>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="flex md:flex-wrap items-center gap-2 md:border-t md:border-white/10 md:pt-4 md:px-2">
          <div className="hidden md:block flex-1 min-w-0">
            <p className="text-sm font-semibold text-white truncate">{user?.name}</p>
            <p className="text-xs text-white/55 capitalize">{user?.role}</p>
          </div>
          <ThemeToggle />
          <button
            type="button"
            onClick={() => signOut.mutate()}
            disabled={signOut.isPending}
            aria-label="Sign out"
            title="Sign out"
            className="p-2 rounded-lg hover:bg-white/10 hover:text-white"
          >
            <LogOut size={18} />
          </button>
          <ErrorNote error={signOut.error} />
        </div>
      </aside>
      <main id="main" className="app-main min-w-0 px-4 sm:px-8 lg:px-10 pt-6 sm:pt-9 pb-28 md:pb-12">
        {system.data?.worker_seems_off && editor && (
          <p role="status" className="no-print mb-6 px-4 py-3 rounded-lg text-sm bg-warn-soft text-warn font-medium">
            {system.data.waiting} waiting for research, but nothing is being processed. Start the
            worker on the server.
          </p>
        )}
        <div className="max-w-6xl mx-auto">
          <ErrorBoundary key={pathname}><Outlet /></ErrorBoundary>
        </div>
      </main>
    </div>
  );
}
