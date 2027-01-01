import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Download, Search, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import Pagination from '../components/Pagination';
import { Badge, Dialog, Empty, ErrorNote, LoadingSpinner, PageTitle, SelectField } from '../components/ui';
import { useAuth } from '../context/auth';
import { api, type CompanyListItem, type CompanyPage } from '../lib/api';
import { ago, AI_USE, countryName, EMAIL_STATUS, FRESHNESS, plural, STATUS } from '../lib/format';
import { useChange, useSectors } from '../lib/queries';

const FILTERS = ['q', 'sector_id', 'reach', 'freshness', 'ai_adoption', 'status', 'country', 'needs_review'] as const;

function ExportDialog({ query, total, onClose }: { query: string; total: number; onClose: () => void }) {
  const [contacts, setContacts] = useState('1');
  const link = (kind: string) => `/api/export/companies.${kind}?${query}${query && '&'}contacts=${contacts}`;
  return (
    <Dialog title={`Export ${plural(total, 'company', 'companies')}`} onClose={onClose}>
      <p className="text-muted text-sm mb-4">
        Uses the filters you have set. Every email says whether it was verified, only published, or
        a guess. Exports are recorded, because they carry personal details out of IntelSync.
      </p>
      <SelectField label="Contacts per company" value={contacts} onChange={(e) => setContacts(e.target.value)}>
        <option value="1">The best one</option>
        <option value="3">Up to 3, one row each</option>
        <option value="10">Up to 10, one row each</option>
      </SelectField>
      <div className="flex flex-wrap gap-2 mt-6">
        <a href={link('xlsx')} className="btn btn-primary" onClick={onClose}>Download Excel</a>
        <a href={link('csv')} className="btn btn-quiet" onClick={onClose}>Download CSV</a>
        <button type="button" className="btn btn-plain ml-auto" onClick={onClose}>Cancel</button>
      </div>
    </Dialog>
  );
}

function Row({
  company,
  selected,
  onSelect,
}: {
  company: CompanyListItem;
  selected: boolean | null;
  onSelect: () => void;
}) {
  const sector = company.sectors.find((s) => s.is_primary)?.sector.name;
  const { contact } = company;
  return (
    <tr className="row-hover border-t border-line align-top max-md:grid max-md:grid-cols-[auto_auto_1fr] max-md:first:border-0">
      {selected !== null && (
        <td className="pl-4 py-3.5 w-8 max-md:row-span-3">
          <input type="checkbox" checked={selected} onChange={onSelect} aria-label={`Select ${company.name}`} className="size-4 mt-1 accent-[var(--link)]" />
        </td>
      )}
      <td className="px-4 py-3.5 md:min-w-52 md:max-w-72 max-md:col-span-2 max-md:pb-0">
        <Link to={`/dashboard/companies/${company.id}`} className="font-semibold hover:underline underline-offset-4 break-words">
          {company.name}
        </Link>
        <span className="block text-[0.8125rem] text-muted truncate">
          {[company.website_domain, company.city ?? (company.country && countryName(company.country))].filter(Boolean).join(', ') || 'No website yet'}
        </span>
      </td>
      <td className="px-4 py-3.5 min-w-40 max-w-56 text-sm max-md:hidden">{sector ?? <span className="text-muted">Not set</span>}</td>
      <td className="px-4 py-3.5 md:min-w-56 md:max-w-72 text-sm max-md:col-span-2 max-md:py-2">
        {contact ? (
          <>
            <span className="font-medium block">{contact.name}</span>
            <span className="text-muted block text-[0.8125rem]">{contact.title}</span>
          </>
        ) : (
          <span className="text-muted">No contact yet</span>
        )}
      </td>
      <td className="px-4 py-3.5 text-sm max-md:pt-0 max-md:pr-0">
        {contact?.email_status ? (
          <Badge tone={EMAIL_STATUS[contact.email_status].tone} title={EMAIL_STATUS[contact.email_status].help}>
            {EMAIL_STATUS[contact.email_status].label}
          </Badge>
        ) : (
          <span className="text-muted"><span className="md:hidden">No email</span><span className="max-md:hidden">None</span></span>
        )}
      </td>
      <td className="px-4 py-3.5 text-sm whitespace-nowrap max-md:pt-0">
        {company.job_status ? (
          <span className="inline-flex items-center gap-2"><span className="live-dot" />{company.job_status === 'running' ? 'Researching' : 'Waiting'}</span>
        ) : (
          <>
            <Badge tone={FRESHNESS[company.freshness].tone}>{FRESHNESS[company.freshness].label}</Badge>
            {company.last_enriched_at && (
              <span className="block text-muted text-[0.8125rem] mt-0.5 max-md:hidden">{ago(company.last_enriched_at)}</span>
            )}
          </>
        )}
      </td>
    </tr>
  );
}

export default function Companies() {
  const { user } = useAuth();
  const editor = user?.role !== 'viewer';
  const [params, setParams] = useSearchParams();
  const [search, setSearch] = useState(params.get('q') ?? '');
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [exporting, setExporting] = useState(false);
  const sectors = useSectors();

  const set = (key: string, value: string) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        if (value) next.set(key, value);
        else next.delete(key);
        if (key !== 'page') next.delete('page');
        return next;
      },
      { replace: true },
    );

  useEffect(() => {
    const timer = setTimeout(() => {
      if (search.trim() !== (params.get('q') ?? '')) set('q', search.trim());
    }, 250);
    return () => clearTimeout(timer);
    // Only typing should start the timer.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  const filters = new URLSearchParams([...params].filter(([key]) => key !== 'page'));
  const active = FILTERS.filter((key) => params.get(key));
  const page = Number(params.get('page')) || 1;
  const companies = useQuery({
    queryKey: ['companies', params.toString()],
    queryFn: () => api<CompanyPage>(`/companies?${params}`),
    placeholderData: keepPreviousData,
    refetchInterval: (query) =>
      query.state.data?.items.some((c) => c.job_status) ? 5_000 : false,
  });
  const research = useChange(['companies', 'activity', 'system'], (ids: string[]) =>
    api<{ queued: number }>('/companies/research', 'POST', { company_ids: ids }),
  );
  const clear = () => {
    setSearch('');
    setParams({}, { replace: true });
  };
  const items = companies.data?.items ?? [];
  const allSelected = items.length > 0 && items.every((c) => selected.has(c.id));
  const toggle = (ids: string[], on: boolean) =>
    setSelected((current) => {
      const next = new Set(current);
      for (const id of ids) {
        if (on) next.add(id);
        else next.delete(id);
      }
      return next;
    });

  const select = (key: string, label: string, options: [string, string][]) => (
    <select
      aria-label={label}
      className={`input text-sm ${params.get(key) ? '!border-link font-semibold' : ''}`}
      value={params.get(key) ?? ''}
      onChange={(e) => set(key, e.target.value)}
    >
      <option value="">{label}</option>
      {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
    </select>
  );

  return (
    <div className="space-y-6">
      <PageTitle
        title="Companies"
        actions={
          <>
            <button type="button" className="btn btn-quiet" disabled={!companies.data?.total} onClick={() => setExporting(true)}>
              <Download size={16} aria-hidden /> Export
            </button>
            {editor && <Link to="/dashboard/add" className="btn btn-primary">Add companies</Link>}
          </>
        }
      />
      <div className="space-y-3">
        <div className="relative">
          <Search size={18} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-muted pointer-events-none" aria-hidden />
          <input
            type="search"
            aria-label="Search companies"
            placeholder="Company, contact, city or website"
            className="input !pl-11 min-h-12"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-2">
          {select('sector_id', 'Any sector', (sectors.data ?? []).map((s) => [String(s.id), s.name]))}
          {select('reach', 'Any contact', [['person', 'Has a named contact'], ['verified', 'Has a verified email'], ['none', 'No contact yet']])}
          {select('freshness', 'Any age', Object.entries(FRESHNESS).map(([id, f]) => [id, f.label]))}
          {select('ai_adoption', 'Any AI use', Object.entries(AI_USE))}
          {select('status', 'Any status', Object.entries(STATUS).map(([id, s]) => [id, s.label]))}
          {select('needs_review', 'Any review', [['true', 'Needs a decision']])}
          {active.length > 0 && (
            <button type="button" className="btn btn-plain justify-self-start" onClick={clear}><X size={16} aria-hidden /> Clear</button>
          )}
        </div>
      </div>
      <ErrorNote error={companies.error ?? sectors.error ?? research.error} />
      {companies.isPending && <LoadingSpinner />}
      {companies.data && companies.data.total === 0 && (
        active.length ? (
          <Empty title="No matches" action={<button type="button" className="btn btn-quiet" onClick={clear}>Clear filters</button>}>
            No company fits every filter you have set.
          </Empty>
        ) : (
          <Empty
            title="No companies yet"
            action={editor && <Link to="/dashboard/add" className="btn btn-primary">Add companies</Link>}
          >
            Paste a list, search the web, or add one by name. Research starts on its own.
          </Empty>
        )
      )}
      {items.length > 0 && companies.data && (
        <>
          <div className="flex flex-wrap items-center min-h-8 gap-3 text-sm text-muted">
            <p aria-live="polite">{plural(companies.data.total, 'company', 'companies')}</p>
            <span className="ml-auto order-last w-48">
              {select('sort', 'Newest first', [['name', 'By name'], ['checked', 'Oldest check first']])}
            </span>
            {selected.size > 0 && (
              <>
                <button
                  type="button"
                  className="btn btn-quiet btn-small"
                  disabled={research.isPending}
                  onClick={() => research.mutate([...selected], { onSuccess: () => setSelected(new Set()) })}
                >
                  Research {selected.size} again
                </button>
                <button type="button" className="btn btn-plain btn-small" onClick={() => setSelected(new Set())}>Clear selection</button>
              </>
            )}
          </div>
          <div className={`card overflow-x-auto transition-opacity ${companies.isPlaceholderData ? 'opacity-60' : ''}`}>
            <table className="w-full text-left max-md:block">
              <thead className="text-[0.8125rem] text-muted max-md:sr-only">
                <tr>
                  {editor && (
                    <th className="pl-4 py-3 w-8">
                      <input type="checkbox" className="size-4 accent-[var(--link)]" aria-label="Select all on this page" checked={allSelected} onChange={() => toggle(items.map((c) => c.id), !allSelected)} />
                    </th>
                  )}
                  {['Company', 'Main sector', 'Best contact', 'Email', 'Research'].map((heading) => (
                    <th key={heading} className="px-4 py-3 font-semibold">{heading}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="max-md:block">
                {items.map((company) => (
                  <Row
                    key={company.id}
                    company={company}
                    selected={editor ? selected.has(company.id) : null}
                    onSelect={() => toggle([company.id], !selected.has(company.id))}
                  />
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={page} pages={companies.data.pages} onChange={(n) => set('page', String(n))} />
        </>
      )}
      {exporting && (
        <ExportDialog query={filters.toString()} total={companies.data?.total ?? 0} onClose={() => setExporting(false)} />
      )}
    </div>
  );
}
