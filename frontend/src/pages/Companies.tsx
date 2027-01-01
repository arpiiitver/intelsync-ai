import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import Pagination from '../components/Pagination';
import { ErrorNote, Field, LoadingSpinner, PageTitle, SelectField } from '../components/ui';
import { useAuth } from '../context/auth';
import { api, type Company, type CompanyPage, type SectorWithCount } from '../lib/api';

const EMPTY = { name: '', website: '', country: '', sector: '' };

function AddCompany({ sectors, onDone }: { sectors: SectorWithCount[]; onDone: () => void }) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState(EMPTY);
  const set = (key: keyof typeof EMPTY) => (event: { target: { value: string } }) =>
    setForm((current) => ({ ...current, [key]: event.target.value }));
  const add = useMutation({
    mutationFn: () =>
      api<Company>('/companies', 'POST', {
        name: form.name,
        website: form.website.trim() || null,
        country: form.country.trim() || null,
        sector_id: form.sector ? Number(form.sector) : null,
      }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['companies'] }),
        queryClient.invalidateQueries({ queryKey: ['sectors'] }),
      ]);
      onDone();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    add.mutate();
  };

  return (
    <form onSubmit={submit} className="card p-5 space-y-4">
      <h2 className="text-lg">Add a company</h2>
      <ErrorNote error={add.error} />
      <div className="grid sm:grid-cols-2 gap-4">
        <Field
          label="Name"
          required
          autoFocus
          maxLength={300}
          value={form.name}
          onChange={set('name')}
        />
        <Field
          label="Website"
          hint="Helps us avoid duplicates."
          value={form.website}
          onChange={set('website')}
        />
        <Field
          label="Country code"
          hint="Two letters, such as IN or AE."
          maxLength={2}
          pattern="[A-Za-z]{2}"
          value={form.country}
          onChange={set('country')}
        />
        <SelectField label="Sector" value={form.sector} onChange={set('sector')}>
          <option value="">Not sure yet</option>
          {sectors.filter((s) => s.is_active).map((s) => (
            <option key={s.id} value={s.id}>{s.name}</option>
          ))}
        </SelectField>
      </div>
      <div className="flex gap-3">
        <button type="submit" disabled={add.isPending} className="btn-primary">
          {add.isPending ? 'Adding…' : 'Add company'}
        </button>
        <button type="button" onClick={onDone} className="btn-secondary">Cancel</button>
      </div>
    </form>
  );
}

export default function Companies() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const sector = params.get('sector') ?? '';
  const [search, setSearch] = useState('');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery(search);
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  const sectors = useQuery({
    queryKey: ['sectors'],
    queryFn: () => api<SectorWithCount[]>('/sectors'),
  });
  const companies = useQuery({
    queryKey: ['companies', { query, sector, page }],
    queryFn: () => {
      const search = new URLSearchParams({ q: query, page: String(page) });
      if (sector) search.set('sector_id', sector);
      return api<CompanyPage>(`/companies?${search}`);
    },
    placeholderData: keepPreviousData,
  });

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <PageTitle title="Companies">Search the SEPC register.</PageTitle>
        {user?.role !== 'viewer' && !adding && (
          <button type="button" onClick={() => setAdding(true)} className="btn-primary">
            Add company
          </button>
        )}
      </div>
      {adding && <AddCompany sectors={sectors.data ?? []} onDone={() => setAdding(false)} />}
      <div className="grid sm:grid-cols-2 gap-4">
        <Field
          label="Name or website"
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <SelectField
          label="Sector"
          value={sector}
          onChange={(e) => {
            setParams(e.target.value ? { sector: e.target.value } : {}, { replace: true });
            setPage(1);
          }}
        >
          <option value="">All sectors</option>
          {sectors.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </SelectField>
      </div>
      <ErrorNote error={companies.error ?? sectors.error} />
      {companies.isPending && <LoadingSpinner />}
      {companies.data && (
        <>
          <p className="text-sm text-muted" aria-live="polite">
            {companies.data.total === 1 ? '1 company' : `${companies.data.total} companies`}
          </p>
          {companies.data.items.length > 0 && (
            <div className="card overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="text-xs text-muted">
                    {['Company', 'Sector', 'Country', 'Last researched'].map((heading) => (
                      <th key={heading} className="p-4 font-bold">{heading}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {companies.data.items.map((company) => (
                    <tr key={company.id} style={{ borderTop: '1px solid var(--border)' }}>
                      <td className="p-4 min-w-48 break-words">
                        <span className="font-bold block">{company.name}</span>
                        {company.website_url && (
                          <a
                            href={company.website_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-xs text-primary underline break-all"
                          >
                            {company.website_domain}
                          </a>
                        )}
                      </td>
                      <td className="p-4 min-w-40">
                        {company.sectors.find((s) => s.is_primary)?.sector.name ?? 'Not set'}
                      </td>
                      <td className="p-4">{company.country ?? 'Not set'}</td>
                      <td className="p-4 whitespace-nowrap">
                        {company.last_enriched_at
                          ? new Date(company.last_enriched_at).toLocaleDateString('en-IN')
                          : 'Never'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pagination page={page} pages={companies.data.pages} onChange={setPage} />
        </>
      )}
    </div>
  );
}
