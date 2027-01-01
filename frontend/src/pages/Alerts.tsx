import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Check, CircleAlert, Info, TriangleAlert } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import Pagination from '../components/Pagination';
import { Empty, ErrorNote, LoadingSpinner, PageTitle } from '../components/ui';
import { useAuth } from '../context/auth';
import { api, type Alert, type Page } from '../lib/api';
import { ago } from '../lib/format';
import { useChange } from '../lib/queries';

const LEVEL: Record<Alert['severity'], { icon: typeof Info; label: string; className: string }> = {
  critical: { icon: CircleAlert, label: 'Critical', className: 'bg-bad-soft text-bad' },
  warning: { icon: TriangleAlert, label: 'Warning', className: 'bg-warn-soft text-warn' },
  info: { icon: Info, label: 'For information', className: 'bg-surface-2 text-muted' },
};

export default function Alerts() {
  const { user } = useAuth();
  const editor = user?.role !== 'viewer';
  const [resolved, setResolved] = useState(false);
  const [page, setPage] = useState(1);
  const alerts = useQuery({
    queryKey: ['alerts', resolved, page],
    queryFn: () => api<Page<Alert>>(`/alerts?resolved=${resolved}&page=${page}`),
    placeholderData: keepPreviousData,
  });
  const resolve = useChange(['alerts', 'stats'], (id: string) => api(`/alerts/${id}/resolve`, 'POST'));
  const clearInfo = useChange(['alerts', 'stats'], () => api('/alerts/resolve-info', 'POST'));
  const pages = Math.max(1, Math.ceil((alerts.data?.total ?? 0) / 20));
  if (alerts.data && page > pages) setPage(pages);

  return (
    <div className="space-y-6 max-w-4xl">
      <PageTitle
        title="Alerts"
        actions={
          <>
            {editor && !resolved && alerts.data?.items.some((a) => a.severity === 'info') && (
              <button type="button" className="btn btn-quiet" disabled={clearInfo.isPending} onClick={() => clearInfo.mutate()}>
                Clear routine ones
              </button>
            )}
            <button type="button" className="btn btn-quiet" onClick={() => { setResolved(!resolved); setPage(1); }}>
              {resolved ? 'Show open' : 'Show handled'}
            </button>
          </>
        }
      >
        What changed since the last check: new leaders, people who may have left, moved websites and
        closures.
      </PageTitle>
      <ErrorNote error={alerts.error ?? resolve.error ?? clearInfo.error} />
      {alerts.isPending && <LoadingSpinner />}
      {alerts.data?.total === 0 && (
        <Empty title={resolved ? 'None handled yet' : 'No open alerts'}>
          Companies are checked again on a schedule, and anything that changes is listed here.
        </Empty>
      )}
      {alerts.data && alerts.data.items.length > 0 && (
        <ul className="card divide-y divide-line">
          {alerts.data.items.map((alert) => {
            const { icon: Icon, label, className } = LEVEL[alert.severity];
            return (
              <li key={alert.id} className="flex items-start gap-4 p-4 sm:px-5">
                <span className={`grid place-items-center size-9 rounded-lg shrink-0 ${className}`}>
                  <Icon size={18} aria-label={label} />
                </span>
                <div className="flex-1 min-w-0">
                  <Link to={`/dashboard/companies/${alert.company_id}`} className="font-medium hover:underline underline-offset-4 break-words">{alert.message}</Link>
                  <p className="text-[0.8125rem] text-muted">{ago(alert.created_at)}</p>
                </div>
                {editor && !alert.resolved_at && (
                  <button type="button" className="btn btn-quiet btn-small" disabled={resolve.isPending} onClick={() => resolve.mutate(alert.id)}>
                    <Check size={15} aria-hidden /> Handled
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      <Pagination page={page} pages={pages} onChange={setPage} />
    </div>
  );
}
