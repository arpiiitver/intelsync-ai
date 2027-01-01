import { useQuery } from '@tanstack/react-query';
import { ArrowRight } from 'lucide-react';
import { lazy, Suspense } from 'react';
import { Link } from 'react-router-dom';
import { BarList, Split } from '../components/charts';
import { Badge, ErrorNote, LoadingSpinner } from '../components/ui';
import { useAuth } from '../context/auth';
import { api, type Activity, type Alert, type Page, type System } from '../lib/api';
import { ago, AI_USE, count, FRESHNESS, plural, type Tone } from '../lib/format';
import { useStats } from '../lib/queries';

const Globe = lazy(() => import('../components/Globe'));

const JOB: Record<Activity['status'], { label: string; tone: Tone }> = {
  queued: { label: 'Waiting', tone: 'plain' },
  running: { label: 'Researching', tone: 'info' },
  succeeded: { label: 'Done', tone: 'good' },
  partial: { label: 'Partly done', tone: 'warn' },
  failed: { label: 'Failed', tone: 'bad' },
};

function Setup({ system }: { system: System }) {
  const steps = [
    { done: system.ai.length > 0, name: 'AI service', why: 'Needed for all research. Gemini and Groq both have free plans.' },
    { done: system.web_search, name: 'Web search (Serper)', why: 'Finds websites, news and new companies.' },
    { done: system.email_checks, name: 'Email checks (Hunter)', why: 'Optional. Without it, emails are never marked as verified.' },
  ];
  if (steps.every((s) => s.done)) return null;
  return (
    <section className="card p-5 sm:p-6">
      <h2 className="text-lg">Finish setting up</h2>
      <p className="text-sm text-muted mt-1">
        Add these keys to the server’s settings file, then restart it.
      </p>
      <ul className="mt-4 grid md:grid-cols-3 gap-x-8 gap-y-4">
        {steps.map((s) => (
          <li key={s.name} className="text-sm">
            <span className="flex flex-wrap items-center gap-2 font-semibold">
              {s.name}
              <Badge tone={s.done ? 'good' : 'warn'}>{s.done ? 'Ready' : 'Not set up'}</Badge>
            </span>
            <span className="block text-muted mt-1">{s.why}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const stats = useStats();
  const activity = useQuery({
    queryKey: ['activity'],
    queryFn: () => api<Activity[]>('/activity?limit=7'),
    refetchInterval: 15_000,
  });
  const alerts = useQuery({
    queryKey: ['alerts', 'latest'],
    queryFn: () => api<Page<Alert>>('/alerts?page_size=5'),
  });
  const system = useQuery({ queryKey: ['system'], queryFn: () => api<System>('/system') });

  if (stats.isPending) return <LoadingSpinner />;
  if (stats.error) return <ErrorNote error={stats.error} />;
  const s = stats.data;
  const share = (n: number) => (s.companies ? `${Math.round((n / s.companies) * 100)}%` : '0%');

  return (
    <div className="space-y-6">
      <section className="relative overflow-hidden rounded-2xl bg-night text-white p-6 sm:p-9">
        <div className="absolute -top-[10%] -right-32 w-[40rem] h-[175%] max-lg:hidden">
          <Suspense fallback={null}><Globe className="w-full h-full" /></Suspense>
        </div>
        <div className="relative pointer-events-none">
          <h1 className="text-[1.75rem] sm:text-4xl tracking-[-0.03em]">
            Hello, {user?.name.split(' ')[0]}
          </h1>
          <p className="text-white/70 mt-2 max-w-[40ch]">
            {s.pending_reviews > 0
              ? `${plural(s.pending_reviews, 'finding')} waiting for someone to decide.`
              : s.companies
                ? 'Nothing is waiting for a decision.'
                : 'The register is empty. Add the first companies to begin.'}
          </p>
          <div className="mt-6 flex flex-wrap gap-3 pointer-events-auto">
            {s.pending_reviews > 0 && (
              <Link to="/dashboard/reviews" className="btn btn-saffron">Review findings</Link>
            )}
            {user?.role !== 'viewer' && (
              <Link
                to="/dashboard/add"
                className={`btn ${s.pending_reviews ? 'border-white/25 text-white bg-night/40 hover:bg-white/10' : 'btn-saffron'}`}
              >
                Add companies
              </Link>
            )}
          </div>
          <dl className="mt-9 flex flex-wrap gap-x-12 gap-y-5">
            {[
              { label: 'Companies', value: s.companies, note: '', to: '/dashboard/companies' },
              { label: 'With a named contact', value: s.with_contact, note: share(s.with_contact), to: '/dashboard/companies?reach=person' },
              { label: 'With a verified email', value: s.with_verified_email, note: share(s.with_verified_email), to: '/dashboard/companies?reach=verified' },
            ].map((tile) => (
              <div key={tile.label} className="flex flex-col-reverse">
                <dt className="text-sm text-white/70">
                  <Link to={tile.to} className="pointer-events-auto hover:underline underline-offset-4">{tile.label}</Link>
                </dt>
                <dd className="text-3xl font-[650] tracking-[-0.03em]">
                  {count(tile.value)}
                  {tile.note && <span className="ml-2 text-base font-medium text-white/60 tracking-normal">{tile.note}</span>}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      {system.data && user?.role === 'admin' && <Setup system={system.data} />}

      <div className="grid lg:grid-cols-[1.7fr_1fr] gap-6 items-start">
        <section className="card p-5 sm:p-6">
          <h2 className="text-lg mb-4">Companies by main sector</h2>
          {s.sectors.length ? (
            <BarList items={s.sectors.map((x) => ({ ...x, label: x.label.replace(/ Services$/, '') }))} href={(item) => `/dashboard/companies?sector_id=${item.id}`} />
          ) : (
            <p className="text-sm text-muted">Sectors appear here once companies have been researched.</p>
          )}
        </section>
        <div className="space-y-6">
          <section className="card p-5 sm:p-6">
            <h2 className="text-lg mb-4">How current the records are</h2>
            <Split
              segments={s.freshness.map((f) => ({
                id: f.id,
                count: f.count,
                label: FRESHNESS[f.id as keyof typeof FRESHNESS].label,
                color: `var(--chart-${f.id})`,
                href: `/dashboard/companies?freshness=${f.id}`,
              })).sort((a, b) => ['fresh', 'due', 'stale', 'never'].indexOf(a.id) - ['fresh', 'due', 'stale', 'never'].indexOf(b.id))}
            />
          </section>
          <section className="card p-5 sm:p-6">
            <h2 className="text-lg mb-3">AI use</h2>
            <ul className="-mx-2">
              {(['ai_specialist', 'uses_ai', 'none_found', 'unknown'] as const).map((id) => (
                <li key={id}>
                  <Link to={`/dashboard/companies?ai_adoption=${id}`} className="row-hover flex justify-between px-2 py-1 rounded-lg text-sm">
                    {AI_USE[id]}
                    <span className="font-semibold tabular-nums">
                      {count(s.ai_adoption.find((a) => a.id === id)?.count ?? 0)}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        </div>
      </div>

      <div className="grid lg:grid-cols-2 gap-6 items-start">
        <section className="card p-5 sm:p-6">
          <h2 className="text-lg mb-3">Latest research</h2>
          <ErrorNote error={activity.error} />
          {activity.data?.length === 0 && <p className="text-sm text-muted">No research yet.</p>}
          <ul className="-mx-2">
            {activity.data?.map((job) => (
              <li key={job.id}>
                <Link to={`/dashboard/companies/${job.company_id}`} className="row-hover flex items-center justify-between gap-3 px-2 py-2 rounded-lg text-sm">
                  <span className="min-w-0">
                    <span className="font-semibold block truncate">{job.company_name}</span>
                    <span className="text-muted text-[0.8125rem]">{ago(job.finished_at ?? job.created_at)}</span>
                  </span>
                  <Badge tone={JOB[job.status].tone}>{JOB[job.status].label}</Badge>
                </Link>
              </li>
            ))}
          </ul>
        </section>
        <section className="card p-5 sm:p-6">
          <div className="flex items-baseline justify-between mb-3">
            <h2 className="text-lg">What changed</h2>
            <Link to="/dashboard/alerts" className="link text-sm inline-flex items-center gap-1">
              All alerts <ArrowRight size={14} aria-hidden />
            </Link>
          </div>
          <ErrorNote error={alerts.error} />
          {alerts.data?.total === 0 && (
            <p className="text-sm text-muted">
              No open alerts. New leaders, moved websites and closures will show up here.
            </p>
          )}
          <ul className="-mx-2">
            {alerts.data?.items.map((alert) => (
              <li key={alert.id}>
                <Link to={`/dashboard/companies/${alert.company_id}`} className="row-hover block px-2 py-2 rounded-lg text-sm">
                  {alert.message}
                  <span className="block text-muted text-[0.8125rem]">{ago(alert.created_at)}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
