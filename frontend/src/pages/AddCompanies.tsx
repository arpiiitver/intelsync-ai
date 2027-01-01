import { useMutation, useQuery } from '@tanstack/react-query';
import { useState, type FormEvent, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Badge, ErrorNote, Field, PageTitle, SelectField, TextField } from '../components/ui';
import { api, type Candidate, type Company, type ImportResult, type System } from '../lib/api';
import { plural } from '../lib/format';
import { useChange, useSectors } from '../lib/queries';

const CHANGED = ['companies', 'sectors', 'stats', 'activity', 'system'];
const cell = (text: string) => `"${text.replaceAll('"', '""')}"`;

function SectorSelect({ value, onChange, empty }: { value: string; onChange: (id: string) => void; empty: string }) {
  const sectors = useSectors();
  return (
    <SelectField label="Sector" value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{empty}</option>
      {sectors.data?.filter((s) => s.is_active).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
    </SelectField>
  );
}

function Result({ result }: { result: ImportResult }) {
  return (
    <div role="status" className="rounded-lg bg-good-soft text-good px-4 py-3 text-sm space-y-2">
      <p className="font-semibold">
        Added {plural(result.added, 'company', 'companies')}.
        {result.duplicates > 0 && ` ${plural(result.duplicates, 'was', 'were')} already in the register.`}
        {result.added > 0 && ' Research has been queued. '}
        {result.added > 0 && <Link to="/dashboard/companies" className="underline">Open the list</Link>}
      </p>
      {result.problems.length > 0 && (
        <ul className="text-bad list-disc pl-5">
          {result.problems.map((problem) => <li key={problem}>{problem}</li>)}
        </ul>
      )}
    </div>
  );
}

function FindOnline() {
  const [sector, setSector] = useState('');
  const [what, setWhat] = useState('');
  const [place, setPlace] = useState('');
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());
  const system = useQuery({ queryKey: ['system'], queryFn: () => api<System>('/system') });
  const ready = system.data?.web_search !== false;
  const find = useMutation({
    mutationFn: () =>
      api<Candidate[]>('/discover', 'POST', {
        sector_id: sector ? Number(sector) : null,
        query: what.trim() || null,
        place: place.trim() || null,
        country: 'IN',
      }),
    onSuccess: (found) => setPicked(new Set(found.filter((c) => !c.known).map((c) => c.domain))),
  });
  const add = useChange(CHANGED, (chosen: Candidate[]) =>
    api<ImportResult>('/companies/import', 'POST', {
      text: ['name,website', ...chosen.map((c) => `${cell(c.name)},${cell(c.domain)}`)].join('\n'),
      // The sector only guided the search. Research decides where each company belongs.
      sector_id: null,
    }),
  );
  const submit = (event: FormEvent) => {
    event.preventDefault();
    add.reset();
    find.mutate();
  };
  const chosen = find.data?.filter((c) => picked.has(c.domain) && !c.known) ?? [];

  return (
    <div className="space-y-6">
      <form onSubmit={submit} className="card p-5 sm:p-6 space-y-4">
        <div className="grid sm:grid-cols-2 gap-4">
          <SectorSelect value={sector} onChange={setSector} empty="Any sector" />
          <Field label="City or state (optional)" maxLength={100} value={place} onChange={(e) => setPlace(e.target.value)} />
          <div className="sm:col-span-2">
            <Field
              label="What they do (optional)"
              hint="More exact words find better matches, such as “cardiac telemedicine providers”."
              maxLength={200}
              value={what}
              onChange={(e) => setWhat(e.target.value)}
            />
          </div>
        </div>
        {!ready && (
          <p className="rounded-lg bg-warn-soft text-warn px-4 py-3 text-sm font-medium">
            Web search is not set up yet. An administrator has to add a Serper key on the server.
            You can still paste a list or add one company.
          </p>
        )}
        <ErrorNote error={find.error} />
        <button type="submit" className="btn btn-primary" disabled={!ready || find.isPending || (!sector && !what.trim())}>
          {find.isPending ? 'Searching…' : 'Search the web'}
        </button>
      </form>
      <ErrorNote error={add.error} />
      {add.data && <Result result={add.data} />}
      {find.data?.length === 0 && <p className="text-muted">Nothing suitable came up. Try other words or a wider area.</p>}
      {find.data && find.data.length > 0 && !add.data && (
        <section className="card">
          <div className="p-5 flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-muted">Untick anything that is not a real company in this field.</p>
            <button type="button" className="btn btn-saffron" disabled={!chosen.length || add.isPending} onClick={() => add.mutate(chosen)}>
              {add.isPending ? 'Adding…' : `Add ${chosen.length} and research`}
            </button>
          </div>
          <ul>
            {find.data.map((c) => (
              <li key={c.domain} className="border-t border-line">
                <label className={`flex gap-4 px-5 py-3.5 row-hover ${c.known ? 'opacity-60' : ''}`}>
                  <input
                    type="checkbox"
                    className="size-4 mt-1 shrink-0 accent-[var(--link)]"
                    disabled={c.known}
                    checked={picked.has(c.domain) && !c.known}
                    onChange={(e) => {
                      const next = new Set(picked);
                      if (e.target.checked) next.add(c.domain);
                      else next.delete(c.domain);
                      setPicked(next);
                    }}
                  />
                  <span className="min-w-0">
                    <span className="font-semibold">{c.name}</span>{' '}
                    <span className="text-muted text-sm break-all">{c.domain}</span>{' '}
                    {c.known && <Badge>Already added</Badge>}
                    <span className="block text-sm text-muted">{c.snippet}</span>
                  </span>
                </label>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function PasteList() {
  const [text, setText] = useState('');
  const [sector, setSector] = useState('');
  const add = useChange(CHANGED, () =>
    api<ImportResult>('/companies/import', 'POST', { text, sector_id: sector ? Number(sector) : null }),
  );
  const submit = (event: FormEvent) => {
    event.preventDefault();
    add.mutate(undefined, { onSuccess: () => setText('') });
  };
  return (
    <form onSubmit={submit} className="card p-5 sm:p-6 space-y-4">
      <ErrorNote error={add.error} />
      {add.data && <Result result={add.data} />}
      <TextField
        label="One company per line"
        hint="Name, website, country, sector. Only the name or the website is needed. Up to 500 at a time."
        rows={9}
        placeholder={'Meridian Diagnostics, meridian.example\nharbour-freight.example'}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <div className="grid sm:grid-cols-2 gap-4 items-end">
        <div>
          <label className="btn btn-quiet w-full focus-within:outline-2 focus-within:outline-link">
            Open a CSV file
            <input
              type="file"
              accept=".csv,.tsv,.txt,text/csv,text/plain"
              className="sr-only"
              onChange={async (e) => {
                const file = e.target.files?.[0];
                e.target.value = '';
                if (file) setText(await file.text());
              }}
            />
          </label>
        </div>
        <SectorSelect value={sector} onChange={setSector} empty="Let research decide" />
      </div>
      <button type="submit" className="btn btn-primary" disabled={add.isPending || !text.trim()}>
        {add.isPending ? 'Adding…' : 'Add companies'}
      </button>
    </form>
  );
}

function OneCompany() {
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: '', website: '', country: '', sector: '' });
  const set = (key: keyof typeof form) => (value: string) => setForm((current) => ({ ...current, [key]: value }));
  const add = useChange(CHANGED, () =>
    api<Company>('/companies', 'POST', {
      name: form.name,
      website: form.website.trim() || null,
      country: form.country.trim() || null,
      sector_id: form.sector ? Number(form.sector) : null,
    }),
  );
  const submit = (event: FormEvent) => {
    event.preventDefault();
    add.mutate(undefined, { onSuccess: (company) => navigate(`/dashboard/companies/${company.id}`) });
  };
  return (
    <form onSubmit={submit} className="card p-5 sm:p-6 space-y-4">
      <ErrorNote error={add.error} />
      <div className="grid sm:grid-cols-2 gap-4">
        <Field label="Name" required maxLength={300} value={form.name} onChange={(e) => set('name')(e.target.value)} />
        <Field label="Website" hint="Leave empty and we will look for it." value={form.website} onChange={(e) => set('website')(e.target.value)} />
        <Field label="Country code" hint="Two letters, such as IN or AE." maxLength={2} pattern="[A-Za-z]{2}" value={form.country} onChange={(e) => set('country')(e.target.value)} />
        <SectorSelect value={form.sector} onChange={set('sector')} empty="Let research decide" />
      </div>
      <button type="submit" disabled={add.isPending} className="btn btn-primary">
        {add.isPending ? 'Adding…' : 'Add and research'}
      </button>
    </form>
  );
}

const WAYS: { id: string; label: string; view: () => ReactNode }[] = [
  { id: 'find', label: 'Search the web', view: () => <FindOnline /> },
  { id: 'list', label: 'Paste a list', view: () => <PasteList /> },
  { id: 'one', label: 'One company', view: () => <OneCompany /> },
];

export default function AddCompanies() {
  const [way, setWay] = useState('find');
  return (
    <div className="space-y-6 max-w-3xl">
      <PageTitle title="Add companies">Research starts by itself once a company is added.</PageTitle>
      <div role="group" aria-label="How to add companies" className="inline-flex flex-wrap gap-1 p-1 rounded-xl bg-surface-2">
        {WAYS.map((w) => (
          <button
            key={w.id}
            type="button"
            aria-pressed={way === w.id}
            onClick={() => setWay(w.id)}
            className={`btn btn-small min-h-9 px-4 ${way === w.id ? 'bg-surface shadow-[var(--shadow)]' : 'text-muted'}`}
          >
            {w.label}
          </button>
        ))}
      </div>
      {WAYS.find((w) => w.id === way)?.view()}
    </div>
  );
}
