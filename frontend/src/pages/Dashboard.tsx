import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { ErrorNote, LoadingSpinner, PageTitle } from '../components/ui';
import { api, type CompanyPage, type SectorWithCount } from '../lib/api';

export default function Dashboard() {
  const sectors = useQuery({
    queryKey: ['sectors'],
    queryFn: () => api<SectorWithCount[]>('/sectors'),
  });
  const companies = useQuery({
    queryKey: ['companies', 'total'],
    queryFn: () => api<CompanyPage>('/companies?page_size=1'),
  });

  if (sectors.isPending || companies.isPending) return <LoadingSpinner />;
  if (sectors.error || companies.error) {
    return <ErrorNote error={sectors.error ?? companies.error} />;
  }

  const classified = sectors.data.reduce((sum, s) => sum + s.company_count, 0);
  const visible = sectors.data.filter((s) => s.is_active || s.company_count > 0);
  const largest = Math.max(1, ...visible.map((s) => s.company_count));

  return (
    <div className="max-w-6xl mx-auto space-y-8">
      <PageTitle title="Dashboard">
        {companies.data.total.toLocaleString('en-IN')}{' '}
        {companies.data.total === 1 ? 'company' : 'companies'},{' '}
        {(companies.data.total - classified).toLocaleString('en-IN')} without a sector.
      </PageTitle>
      <section>
        <h2 className="text-lg mb-4">Companies by sector</h2>
        <ul className="grid sm:grid-cols-2 xl:grid-cols-3 gap-3">
          {visible.map((sector) => (
            <li key={sector.id}>
              <Link
                to={`/dashboard/companies?sector=${sector.id}`}
                className="card block p-4 h-full hover:border-[var(--border-strong)]"
              >
                <span className="flex items-start justify-between gap-3 text-sm font-semibold">
                  {sector.name}
                  <span className="tabular-nums font-extrabold">{sector.company_count}</span>
                </span>
                <span
                  className="block h-1 rounded-full mt-3"
                  style={{
                    width: `${(sector.company_count / largest) * 100}%`,
                    background: 'var(--sky)',
                  }}
                />
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
