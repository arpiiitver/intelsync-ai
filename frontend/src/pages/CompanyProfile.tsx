import { useQuery } from '@tanstack/react-query';
import { ExternalLink, Mail, MoreHorizontal, Phone, Printer, RefreshCw } from 'lucide-react';
import { useId, useState, type FormEvent, type ReactNode } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import ProofMark from '../components/Proof';
import Research from '../components/Research';
import { Badge, Dialog, ErrorNote, Field, LoadingSpinner, SelectField, TextField } from '../components/ui';
import { useAuth } from '../context/auth';
import { api, type Change, type CompanyDetail, type CompanyStatus, type Contact, type Person } from '../lib/api';
import { AI_USE, countryName, day, EMAIL_STATUS, fieldName, FRESHNESS, isOpen, plural, STATUS } from '../lib/format';
import { useChange, useSectors } from '../lib/queries';

const CHANGED = ['company', 'changes', 'companies', 'stats', 'sectors', 'reviews', 'alerts', 'activity'];

function ContactLine({ contact }: { contact: Contact }) {
  const Icon = contact.kind === 'email' ? Mail : Phone;
  const works = contact.status !== 'invalid';
  return (
    <li className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
      <span className="inline-flex items-center gap-2 min-w-0 max-w-full">
      <Icon size={15} className="text-muted shrink-0" aria-hidden />
      {works ? (
        <a className="link break-all" href={contact.kind === 'email' ? `mailto:${contact.value}` : `tel:${contact.value.replace(/[^\d+]/g, '')}`}>
          {contact.value}
        </a>
      ) : (
        <span className="line-through text-muted break-all">{contact.value}</span>
      )}
      </span>
      <span className="inline-flex items-center gap-2">
      {contact.kind === 'email' && (
        <Badge tone={EMAIL_STATUS[contact.status].tone} title={EMAIL_STATUS[contact.status].help}>
          {EMAIL_STATUS[contact.status].label}
        </Badge>
      )}
      <ProofMark proof={contact.proof} of={contact.value} />
      </span>
    </li>
  );
}

function PersonMenu({ person, onErase, onLeft }: { person: Person; onErase: () => void; onLeft: () => void }) {
  const id = useId();
  return (
    <span className="no-print shrink-0">
      <button
        type="button"
        popoverTarget={id}
        aria-label={`More about ${person.name}`}
        className="btn btn-plain btn-small px-1.5"
        onClick={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          const menu = document.getElementById(id);
          if (menu) {
            menu.style.top = `${Math.min(box.bottom + 4, window.innerHeight - 120)}px`;
            menu.style.left = `${Math.max(12, box.right - 224)}px`;
            menu.style.transformOrigin = '100% 0';
          }
        }}
      >
        <MoreHorizontal size={18} />
      </button>
      <span id={id} popover="auto" className="pop !w-56 !p-1.5">
        <button type="button" popoverTarget={id} className="btn btn-plain w-full !justify-start" onClick={onLeft}>Has left the company</button>
        <button type="button" popoverTarget={id} className="btn btn-plain w-full !justify-start !text-bad" onClick={onErase}>Erase and never add again</button>
      </span>
    </span>
  );
}

function PersonBlock({ person, best, menu }: { person: Person; best?: boolean; menu?: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className={`flex flex-wrap items-center gap-x-2 font-semibold ${best ? 'text-xl tracking-[-0.02em]' : ''}`}>
          {person.name}
          {person.linkedin_url && (
            <a href={person.linkedin_url} target="_blank" rel="noopener noreferrer" className="link text-[0.8125rem] font-medium tracking-normal inline-flex items-center gap-1">
              LinkedIn <ExternalLink size={12} aria-label="(opens in a new tab)" />
            </a>
          )}
        </p>
        <div className={`${best ? '' : 'text-sm'} text-muted`}>
          {person.title}{' '}
          <ProofMark proof={person.proof} of={`${person.name}’s job title`} />
        </div>
        {person.contacts.length > 0 ? (
          <ul className="mt-2.5 space-y-1.5">
            {person.contacts.map((c) => <ContactLine key={c.id} contact={c} />)}
          </ul>
        ) : (
          best && <p className="mt-2.5 text-sm text-muted">No direct email or phone found. Try the company’s general contacts.</p>
        )}
      </div>
      {menu}
    </div>
  );
}

function Fact({ label, children, proof }: { label: string; children: ReactNode; proof?: CompanyDetail['proofs'][string] }) {
  if (children === null || children === undefined || children === '') return null;
  return (
    <div className="py-2.5 border-t border-line first:border-0 first:pt-0">
      <dt className="text-[0.8125rem] text-muted">{label}</dt>
      <dd className="flex items-start justify-between gap-3 mt-0.5 font-medium break-words">
        <span className="min-w-0">{children}</span>
        <ProofMark proof={proof} of={label.toLowerCase()} />
      </dd>
    </div>
  );
}

function Notes({ company, field, title }: { company: CompanyDetail; field: string; title: string }) {
  const notes = company.notes.filter((n) => n.field === field);
  if (!notes.length) return null;
  return (
    <div>
      <h3 className="text-[0.9375rem] mb-2">{title}</h3>
      <ul className="space-y-1.5">
        {notes.map((n) => (
          <li key={n.value} className="flex items-start justify-between gap-3">
            <span>
              {field === 'news' && n.proof.url ? (
                <a href={n.proof.url} target="_blank" rel="noopener noreferrer" className="link">{n.value}</a>
              ) : n.value}
            </span>
            <ProofMark proof={n.proof} of={n.value} />
          </li>
        ))}
      </ul>
    </div>
  );
}

function EditCompany({ company, onClose }: { company: CompanyDetail; onClose: () => void }) {
  const sectors = useSectors();
  const current = company.sectors.find((s) => s.is_primary)?.sector.id;
  const initial = {
    name: company.name,
    website: company.website_url ?? '',
    legal_name: company.legal_name ?? '',
    country: company.country ?? '',
    city: company.city ?? '',
    employee_range: company.employee_range ?? '',
    founded_year: company.founded_year?.toString() ?? '',
    linkedin_url: company.linkedin_url ?? '',
    status: company.status as string,
    description: company.description ?? '',
  };
  const [form, setForm] = useState(initial);
  const [sector, setSector] = useState(current ? String(current) : '');
  const save = useChange(CHANGED, async () => {
    // Only what was edited is sent, so untouched research is not marked as entered by hand.
    const edited = Object.fromEntries(
      (Object.keys(form) as (keyof typeof form)[])
        .filter((key) => form[key].trim() !== initial[key])
        .map((key) => {
          const value = form[key].trim() || null;
          return [key, key === 'founded_year' && value ? Number(value) : value];
        }),
    );
    if (Object.keys(edited).length) await api(`/companies/${company.id}`, 'PATCH', edited);
    if (sector && Number(sector) !== current) {
      await api(`/companies/${company.id}/sector`, 'PUT', { sector_id: Number(sector) });
    }
  });
  const field = (key: keyof typeof form) => ({
    value: form[key],
    onChange: (e: { target: { value: string } }) => setForm((f) => ({ ...f, [key]: e.target.value })),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(undefined, { onSuccess: onClose });
  };
  return (
    <Dialog title="Edit company" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <p className="text-sm text-muted">Research will never overwrite what you enter here.</p>
        <ErrorNote error={save.error} />
        <div className="grid sm:grid-cols-2 gap-4">
          <Field label="Name" required maxLength={300} {...field('name')} />
          <SelectField label="Main sector" value={sector} onChange={(e) => setSector(e.target.value)}>
            <option value="" disabled>Not set</option>
            {sectors.data?.filter((s) => s.is_active || s.id === current).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </SelectField>
          <Field label="Website" {...field('website')} />
          <Field label="LinkedIn page" placeholder="https://www.linkedin.com/company/…" {...field('linkedin_url')} />
          <Field label="Legal name" {...field('legal_name')} />
          <SelectField label="Status" {...field('status')}>
            {(Object.keys(STATUS) as CompanyStatus[]).map((s) => <option key={s} value={s}>{STATUS[s].label}</option>)}
          </SelectField>
          <Field label="City" {...field('city')} />
          <Field label="Country code" maxLength={2} pattern="[A-Za-z]{2}" {...field('country')} />
          <Field label="Employees" maxLength={32} {...field('employee_range')} />
          <Field label="Founded" inputMode="numeric" pattern="\d{4}" maxLength={4} {...field('founded_year')} />
        </div>
        <TextField label="Description" rows={4} maxLength={2000} {...field('description')} />
        <div className="flex gap-2">
          <button type="submit" className="btn btn-primary" disabled={save.isPending}>{save.isPending ? 'Saving…' : 'Save'}</button>
          <button type="button" className="btn btn-plain" onClick={onClose}>Cancel</button>
        </div>
      </form>
    </Dialog>
  );
}

function AddPerson({ company, onClose }: { company: CompanyDetail; onClose: () => void }) {
  const [form, setForm] = useState({ name: '', title: '', email: '', linkedin_url: '' });
  const add = useChange(CHANGED, () =>
    api(`/companies/${company.id}/people`, 'POST', {
      name: form.name, title: form.title,
      email: form.email.trim() || null, linkedin_url: form.linkedin_url.trim() || null,
    }),
  );
  const field = (key: keyof typeof form) => ({
    value: form[key],
    onChange: (e: { target: { value: string } }) => setForm((f) => ({ ...f, [key]: e.target.value })),
  });
  return (
    <Dialog title="Add a contact" onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          add.mutate(undefined, { onSuccess: onClose });
        }}
      >
        <ErrorNote error={add.error} />
        <Field label="Full name" required maxLength={200} {...field('name')} />
        <Field label="Job title" required maxLength={200} {...field('title')} />
        <Field label="Work email (optional)" type="email" {...field('email')} />
        <Field label="LinkedIn profile (optional)" placeholder="https://www.linkedin.com/in/…" {...field('linkedin_url')} />
        <div className="flex gap-2">
          <button type="submit" className="btn btn-primary" disabled={add.isPending}>{add.isPending ? 'Adding…' : 'Add contact'}</button>
          <button type="button" className="btn btn-plain" onClick={onClose}>Cancel</button>
        </div>
      </form>
    </Dialog>
  );
}

function ErasePerson({ person, onClose }: { person: Person; onClose: () => void }) {
  const [reason, setReason] = useState('');
  const erase = useChange(CHANGED, () => api(`/positions/${person.position_id}/erase`, 'POST', { reason }));
  return (
    <Dialog title={`Erase ${person.name}?`} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          erase.mutate(undefined, { onSuccess: onClose });
        }}
      >
        <p className="text-sm text-muted">
          Use this when someone asks not to be listed. Their name, contact details and every quote
          that mentions them are deleted, and research will not add them to this company again. This
          cannot be undone.
        </p>
        <ErrorNote error={erase.error} />
        <Field label="Reason, without naming them" required maxLength={500} placeholder="Asked by email on 4 January" value={reason} onChange={(e) => setReason(e.target.value)} />
        <div className="flex gap-2">
          <button type="submit" className="btn btn-danger" disabled={erase.isPending}>{erase.isPending ? 'Erasing…' : 'Erase'}</button>
          <button type="button" className="btn btn-plain" onClick={onClose}>Cancel</button>
        </div>
      </form>
    </Dialog>
  );
}

function DeleteCompany({ company, onClose }: { company: CompanyDetail; onClose: () => void }) {
  const navigate = useNavigate();
  const [optedOut, setOptedOut] = useState(false);
  const remove = useChange(['companies', 'stats', 'sectors', 'reviews', 'alerts', 'activity'], () =>
    api(`/companies/${company.id}?opted_out=${optedOut}`, 'DELETE'),
  );
  return (
    <Dialog title={`Delete ${company.name}?`} onClose={onClose}>
      <p className="text-sm text-muted mb-4">Its contacts, sources and history are deleted too. This cannot be undone.</p>
      <ErrorNote error={remove.error} />
      {company.website_domain && (
        <label className="flex gap-3 text-sm mb-5">
          <input type="checkbox" className="mt-1" checked={optedOut} onChange={(e) => setOptedOut(e.target.checked)} />
          They asked not to be listed. Never add {company.website_domain} again.
        </label>
      )}
      <div className="flex gap-2">
        <button type="button" className="btn btn-danger" disabled={remove.isPending} onClick={() => remove.mutate(undefined, { onSuccess: () => navigate('/dashboard/companies', { replace: true }) })}>
          {remove.isPending ? 'Deleting…' : 'Delete company'}
        </button>
        <button type="button" className="btn btn-plain" onClick={onClose}>Cancel</button>
      </div>
    </Dialog>
  );
}

function History({ id }: { id: string }) {
  const changes = useQuery({ queryKey: ['changes', id], queryFn: () => api<Change[]>(`/companies/${id}/changes`) });
  if (!changes.data?.length) return null;
  return (
    <section className="card p-5">
      <h2 className="text-lg mb-3">History</h2>
      <ol className="space-y-3 text-sm">
        {changes.data.slice(0, 12).map((c) => (
          <li key={c.id}>
            <span className="font-medium">{fieldName(c.field)}</span>
            <span className="block text-muted break-words">
              {c.old_value && c.new_value ? `${c.old_value} → ${c.new_value}` : (c.new_value ?? c.old_value)}
            </span>
            <time dateTime={c.detected_at} className="text-[0.8125rem] text-muted">{day(c.detected_at)}</time>
          </li>
        ))}
      </ol>
    </section>
  );
}

type Open = 'edit' | 'person' | 'delete' | { erase: Person } | null;

export default function CompanyProfile() {
  const { id = '' } = useParams();
  const { user } = useAuth();
  const editor = user?.role !== 'viewer';
  const [open, setOpen] = useState<Open>(null);
  const company = useQuery({
    queryKey: ['company', id],
    queryFn: () => api<CompanyDetail>(`/companies/${id}`),
    refetchInterval: (query) => (isOpen(query.state.data?.job) ? 2_500 : false),
  });
  const research = useChange(['company', 'companies', 'activity', 'system'], () => api(`/companies/${id}/research`, 'POST'));
  const left = useChange(CHANGED, (position: string) => api(`/positions/${position}/left`, 'POST'));

  if (company.isPending) return <LoadingSpinner />;
  if (company.error) return <ErrorNote error={company.error} />;
  const c = company.data;
  const primary = c.sectors.find((s) => s.is_primary);
  const others = c.sectors.filter((s) => !s.is_primary);
  const [best, ...rest] = c.people;
  const busy = isOpen(c.job);
  const close = () => setOpen(null);
  const menu = (person: Person) =>
    editor && <PersonMenu person={person} onErase={() => setOpen({ erase: person })} onLeft={() => left.mutate(person.position_id)} />;
  const about = c.description || c.notes.length > 0;

  return (
    <article>
      <header className="flex flex-wrap items-start justify-between gap-x-8 gap-y-5 mb-7">
        <div className="min-w-0">
          <Link to="/dashboard/companies" className="link text-sm no-print">Companies</Link>
          <h1 className="text-3xl sm:text-[2.5rem] tracking-[-0.035em] mt-1 break-words">{c.name}</h1>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2 mt-3">
            {c.website_url && (
              <a href={c.website_url} target="_blank" rel="noopener noreferrer" className="link inline-flex items-center gap-1 font-medium">
                {c.website_domain} <ExternalLink size={14} aria-label="(opens in a new tab)" />
              </a>
            )}
            <span className="inline-flex items-center gap-1.5">
              <Badge tone={STATUS[c.status].tone}>{STATUS[c.status].label}</Badge>
              <ProofMark proof={c.proofs.status} of="trading status" />
            </span>
            <Badge tone={FRESHNESS[c.freshness].tone}>
              {FRESHNESS[c.freshness].label}{c.last_enriched_at && `, checked ${day(c.last_enriched_at)}`}
            </Badge>
          </div>
        </div>
        <div className="flex flex-wrap gap-2 no-print">
          <button type="button" className="btn btn-quiet" onClick={() => window.print()}><Printer size={16} aria-hidden /> Print or PDF</button>
          {editor && (
            <>
              <button type="button" className="btn btn-quiet" onClick={() => setOpen('edit')}>Edit</button>
              <button type="button" className="btn btn-primary" disabled={busy || research.isPending} onClick={() => research.mutate()}>
                <RefreshCw size={16} aria-hidden className={busy ? 'animate-spin' : ''} />
                {busy ? 'Researching…' : c.last_enriched_at ? 'Research again' : 'Research'}
              </button>
            </>
          )}
        </div>
      </header>

      <div className="space-y-4 mb-6 empty:hidden">
        <ErrorNote error={research.error ?? left.error} />
        {c.open_reviews > 0 && (
          <p className="no-print rounded-lg bg-warn-soft text-warn px-4 py-3 text-sm font-medium">
            {plural(c.open_reviews, 'finding')} about this company {c.open_reviews === 1 ? 'needs' : 'need'} a decision.{' '}
            <Link to="/dashboard/reviews" className="underline">Review</Link>
          </p>
        )}
      </div>

      <div className="grid lg:grid-cols-[1.75fr_1fr] gap-6 items-start">
        <div className="space-y-6 min-w-0">
          <section className="card overflow-hidden">
            <div className="p-5 sm:p-6">
              <div className="flex items-center justify-between gap-3 mb-3">
                <h2 className="text-sm text-muted tracking-normal font-semibold">Best contact for SEPC</h2>
                {editor && <button type="button" className="btn btn-plain btn-small no-print" onClick={() => setOpen('person')}>Add a contact</button>}
              </div>
              {best ? (
                <PersonBlock person={best} best menu={menu(best)} />
              ) : (
                <p className="text-muted">{busy ? 'Research is looking for the right person.' : 'Nobody has been found yet.'}</p>
              )}
            </div>
            {rest.length > 0 && (
              <ol className="divide-y divide-line border-t border-line" start={2} aria-label="Other contacts, best first">
                {rest.map((p) => <li key={p.position_id} className="px-5 sm:px-6 py-4"><PersonBlock person={p} menu={menu(p)} /></li>)}
              </ol>
            )}
          </section>

          {about && (
            <section className="card p-5 sm:p-6 space-y-6">
              <div>
                <h2 className="text-lg mb-2">About</h2>
                {c.description && (
                  <div className="max-w-[68ch] leading-relaxed">{c.description}{' '}<ProofMark proof={c.proofs.description} of="description" /></div>
                )}
              </div>
              <Notes company={c} field="offering" title="What they offer" />
              <Notes company={c} field="positioning" title="Place in the sector" />
              <Notes company={c} field="export_relevance" title="Work across borders" />
              <Notes company={c} field="growth_signal" title="Signs of growth" />
              <Notes company={c} field="news" title="In the news" />
            </section>
          )}

          {c.former_people.length > 0 && (
            <details className="card p-5 no-print">
              <summary className="font-semibold">Earlier roles ({c.former_people.length})</summary>
              <ul className="mt-3 space-y-2 text-sm">
                {c.former_people.map((p) => <li key={p.position_id}>{p.name}<span className="text-muted">, {p.title}</span></li>)}
              </ul>
            </details>
          )}
        </div>

        <div className="space-y-6 min-w-0">
          {c.job && (busy || c.job.status !== 'succeeded') && (
            <section className="card p-5 no-print">
              <h2 className="text-lg mb-2">Research</h2>
              <Research job={c.job} />
            </section>
          )}
          <section className="card p-5">
            <h2 className="text-lg mb-4">Facts</h2>
            <dl>
              <Fact label="Main sector" proof={c.proofs.primary_sector}>
                {primary ? (
                  <>
                    {primary.sector.name}
                    {primary.reason && <span className="block text-[0.8125rem] text-muted font-normal mt-1">{primary.reason}</span>}
                  </>
                ) : 'Not decided'}
              </Fact>
              <Fact label="Also works in">{others.map((s) => s.sector.name).join(', ')}</Fact>
              <Fact label="AI use" proof={c.proofs.ai_adoption}>{AI_USE[c.ai_adoption]}</Fact>
              <Fact label="Legal name" proof={c.proofs.legal_name}>{c.legal_name}</Fact>
              <Fact label="Registration number" proof={c.proofs.registration_number}>{c.registration_number && <span className="break-all">{c.registration_number}</span>}</Fact>
              <Fact label="Founded" proof={c.proofs.founded_year}>{c.founded_year}</Fact>
              <Fact label="Employees" proof={c.proofs.employee_range}>{c.employee_range}</Fact>
              <Fact label="Country" proof={c.proofs.country}>{c.country && countryName(c.country)}</Fact>
              <Fact label="City" proof={c.proofs.city}>{c.city}</Fact>
              <Fact label="Address" proof={c.proofs.address}>{c.address}</Fact>
              <Fact label="LinkedIn" proof={c.proofs.linkedin_url}>
                {c.linkedin_url && <a href={c.linkedin_url} target="_blank" rel="noopener noreferrer" className="link">Company page</a>}
              </Fact>
            </dl>
          </section>
          {c.contacts.length > 0 && (
            <section className="card p-5">
              <h2 className="text-lg mb-4">General contacts</h2>
              <ul className="space-y-2.5">{c.contacts.map((x) => <ContactLine key={x.id} contact={x} />)}</ul>
            </section>
          )}
          <div className="no-print"><History id={id} /></div>
          {user?.role === 'admin' && (
            <button type="button" className="btn btn-danger w-full no-print" onClick={() => setOpen('delete')}>Delete this company</button>
          )}
        </div>
      </div>

      {open === 'edit' && <EditCompany company={c} onClose={close} />}
      {open === 'person' && <AddPerson company={c} onClose={close} />}
      {open === 'delete' && <DeleteCompany company={c} onClose={close} />}
      {open && typeof open === 'object' && <ErasePerson person={open.erase} onClose={close} />}
    </article>
  );
}
