import { useMutation, useQuery } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { Badge, ErrorNote, Field, LoadingSpinner, PageTitle, SelectField } from '../components/ui';
import { useAuth } from '../context/auth';
import {
  api,
  type Invite,
  type Role,
  type SingleUseLink,
  type Suppression,
  type System,
  type User,
} from '../lib/api';
import { day, dayAndTime as when } from '../lib/format';
import { useChange, useSectors } from '../lib/queries';

const ROLES: { value: Role; label: string }[] = [
  { value: 'viewer', label: 'Viewer: read only' },
  { value: 'analyst', label: 'Analyst: also add, edit and review' },
  { value: 'admin', label: 'Admin: also manage people and sectors' },
];

const divider = { borderTop: '1px solid var(--border)' };

function LinkBox({ label, value }: { label: string; value: SingleUseLink }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="p-4 rounded-lg space-y-2" style={{ background: 'var(--good-soft)' }}>
      <p className="text-sm font-semibold">{label}</p>
      <p className="text-xs">
        Send this link privately. It works once, expires {when(value.expires_at)}, and will not be
        shown again.
      </p>
      <div className="flex gap-2">
        <input
          readOnly
          aria-label={label}
          value={value.link}
          onFocus={(e) => e.target.select()}
          className="input"
        />
        <button
          type="button"
          className="btn btn-quiet shrink-0"
          onClick={() => navigator.clipboard.writeText(value.link).then(() => setCopied(true))}
        >
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
    </div>
  );
}

function Invites() {
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<Role>('viewer');
  const invites = useQuery({ queryKey: ['invites'], queryFn: () => api<Invite[]>('/invites') });
  const create = useChange(['invites'], async (input: { email: string; role: Role }) => ({
    ...(await api<SingleUseLink>('/invites', 'POST', input)),
    email: input.email,
  }));
  const cancel = useChange(['invites'], (id: string) => api(`/invites/${id}`, 'DELETE'));
  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate({ email, role }, { onSuccess: () => setEmail('') });
  };

  return (
    <section className="card p-5 sm:p-6 space-y-4">
      <h2 className="text-lg">Invite someone</h2>
      <ErrorNote error={create.error ?? cancel.error ?? invites.error} />
      <form onSubmit={submit} className="grid sm:grid-cols-[1fr_1fr_auto] gap-4 items-end">
        <Field
          label="Email"
          type="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <SelectField label="Role" value={role} onChange={(e) => setRole(e.target.value as Role)}>
          {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
        </SelectField>
        <button type="submit" disabled={create.isPending} className="btn btn-primary">
          Create link
        </button>
      </form>
      {create.data && (
        <LinkBox
          key={create.data.link}
          label={`Invitation for ${create.data.email}`}
          value={create.data}
        />
      )}
      {invites.data && invites.data.length > 0 && (
        <ul className="text-sm">
          {invites.data.map((invite) => (
            <li
              key={invite.id}
              className="py-3 flex flex-wrap items-center justify-between gap-2"
              style={divider}
            >
              <span className="min-w-0 break-words">
                {invite.email} ({invite.role}), expires {when(invite.expires_at)}
              </span>
              <button
                type="button"
                className="btn btn-plain btn-small !text-bad"
                disabled={cancel.isPending}
                onClick={() => cancel.mutate(invite.id)}
              >
                Cancel<span className="sr-only"> invitation for {invite.email}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function People() {
  const { user: me } = useAuth();
  const users = useQuery({ queryKey: ['users'], queryFn: () => api<User[]>('/users') });
  const update = useChange(['users'], ({ id, ...body }: { id: string } & Partial<User>) =>
    api<User>(`/users/${id}`, 'PATCH', body),
  );
  const reset = useMutation({
    mutationFn: async (user: User) => ({
      ...(await api<SingleUseLink>(`/users/${user.id}/reset-link`, 'POST')),
      email: user.email,
    }),
  });

  return (
    <section className="card p-5 sm:p-6 space-y-4">
      <h2 className="text-lg">Who can sign in</h2>
      <ErrorNote error={users.error ?? update.error ?? reset.error} />
      {users.isPending && <LoadingSpinner />}
      {reset.data && (
        <LinkBox
          key={reset.data.link}
          label={`Password reset for ${reset.data.email}`}
          value={reset.data}
        />
      )}
      <ul className="text-sm">
        {users.data?.map((user) => (
          <li
            key={user.id}
            className="py-3 flex flex-wrap items-center justify-between gap-3"
            style={divider}
          >
            <span className="min-w-0 break-words">
              <span className="font-semibold block">
                {user.name}
                {user.id === me?.id && ' (you)'}
                {!user.is_active && ' (deactivated)'}
              </span>
              <span className="text-muted">
                {[user.email, user.designation].filter(Boolean).join(' · ')}
              </span>
            </span>
            {user.id === me?.id ? (
              <span className="text-muted capitalize">{user.role}</span>
            ) : (
              <span className="flex flex-wrap items-center gap-3">
                <select
                  aria-label={`Role for ${user.email}`}
                  className="input !w-auto !min-h-9 !py-1"
                  value={user.role}
                  disabled={update.isPending}
                  onChange={(e) => update.mutate({ id: user.id, role: e.target.value as Role })}
                >
                  {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label.split(':')[0]}</option>)}
                </select>
                {user.is_active && (
                  <button
                    type="button"
                    className="btn btn-plain btn-small"
                    disabled={reset.isPending}
                    onClick={() => reset.mutate(user)}
                  >
                    Reset password<span className="sr-only"> for {user.email}</span>
                  </button>
                )}
                <button
                  type="button"
                  className="btn btn-plain btn-small"
                  disabled={update.isPending}
                  onClick={() => update.mutate({ id: user.id, is_active: !user.is_active })}
                >
                  {user.is_active ? 'Deactivate' : 'Reactivate'}
                  <span className="sr-only"> {user.email}</span>
                </button>
              </span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Sectors() {
  const [name, setName] = useState('');
  const sectors = useSectors();
  const create = useChange(['sectors'], (input: string) => api('/sectors', 'POST', { name: input }));
  const update = useChange(['sectors'], ({ id, ...body }: { id: number; is_active: boolean }) =>
    api(`/sectors/${id}`, 'PATCH', body),
  );
  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate(name, { onSuccess: () => setName('') });
  };

  return (
    <section className="card p-5 sm:p-6 space-y-4">
      <h2 className="text-lg">Sectors</h2>
      <p className="text-sm text-muted">
        Companies can only be placed in sectors that are switched on. Switching one off keeps the
        companies already in it.
      </p>
      <ErrorNote error={sectors.error ?? create.error ?? update.error} />
      {sectors.isPending && <LoadingSpinner />}
      <ul className="grid md:grid-cols-2 gap-x-8 text-sm">
        {sectors.data?.map((sector) => (
          <li key={sector.id} style={divider}>
            <label className="py-2.5 flex items-center gap-3 cursor-pointer">
              <input
                type="checkbox"
                checked={sector.is_active}
                disabled={update.isPending}
                onChange={(e) => update.mutate({ id: sector.id, is_active: e.target.checked })}
              />
              <span className={sector.is_active ? '' : 'text-muted line-through'}>
                {sector.name}
              </span>
            </label>
          </li>
        ))}
      </ul>
      <form onSubmit={submit} className="flex gap-3 items-end">
        <div className="flex-1">
          <Field
            label="New sector"
            required
            maxLength={200}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </div>
        <button type="submit" disabled={create.isPending} className="btn btn-quiet">Add</button>
      </form>
    </section>
  );
}

function Services() {
  const system = useQuery({ queryKey: ['system'], queryFn: () => api<System>('/system') });
  const s = system.data;
  const rows = s && [
    { name: 'AI services', value: s.ai.length ? s.ai.join(', then ') : 'None set up', ok: s.ai.length > 0 },
    { name: 'Web search', value: s.web_search ? 'Serper' : 'Not set up', ok: s.web_search },
    { name: 'Email checks', value: s.email_checks ? 'Hunter' : 'Not set up', ok: s.email_checks },
    { name: 'Pages that need JavaScript', value: s.browser ? 'Opened in a browser' : 'Skipped', ok: s.browser },
    { name: 'Research queue', value: `${s.running} running, ${s.waiting} waiting`, ok: !s.worker_seems_off },
  ];
  return (
    <section className="card p-5 sm:p-6">
      <h2 className="text-lg">Services</h2>
      <p className="text-sm text-muted mt-1 mb-3">
        Set in the server’s settings file. Companies are checked again every {s?.recheck_days ?? 60} days.
      </p>
      <ErrorNote error={system.error} />
      <dl>
        {rows?.map((row) => (
          <div key={row.name} className="py-2.5 flex flex-wrap justify-between gap-x-6 gap-y-1 text-sm" style={divider}>
            <dt className="font-semibold">{row.name}</dt>
            <dd><Badge tone={row.ok ? 'good' : 'plain'}>{row.value}</Badge></dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

const KINDS = { email: 'Email address', phone: 'Phone number', linkedin: 'LinkedIn address', domain: 'Company website' };

function OptOuts() {
  const [form, setForm] = useState({ kind: 'email', value: '', reason: '' });
  const list = useQuery({ queryKey: ['suppressions'], queryFn: () => api<Suppression[]>('/suppressions') });
  const add = useChange(['suppressions'], () => api('/suppressions', 'POST', form));
  const submit = (event: FormEvent) => {
    event.preventDefault();
    add.mutate(undefined, { onSuccess: () => setForm({ ...form, value: '', reason: '' }) });
  };
  return (
    <section className="card p-5 sm:p-6 space-y-4">
      <h2 className="text-lg">Opt-outs</h2>
      <p className="text-sm text-muted">
        Details that must never be collected again. Only a scrambled fingerprint is stored, so the
        list itself does not reveal anyone. To remove a person completely, use the menu beside their
        name on the company page.
      </p>
      <ErrorNote error={add.error ?? list.error} />
      <form onSubmit={submit} className="grid sm:grid-cols-[11rem_1fr_1fr_auto] gap-4 items-end">
        <SelectField label="Kind" value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>
          {Object.entries(KINDS).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </SelectField>
        <Field label="Value" required minLength={3} maxLength={320} value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} />
        <Field label="Reason" required maxLength={500} value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} />
        <button type="submit" className="btn btn-quiet" disabled={add.isPending}>Add</button>
      </form>
      {list.data && list.data.length > 0 && (
        <ul className="text-sm max-h-64 overflow-y-auto">
          {list.data.map((s) => (
            <li key={s.id} className="py-2.5 flex justify-between gap-4" style={divider}>
              <span><span className="font-semibold">{KINDS[s.kind as keyof typeof KINDS] ?? 'Person'}</span> <span className="text-muted">{s.reason}</span></span>
              <span className="text-muted whitespace-nowrap">{day(s.created_at)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export default function Admin() {
  return (
    <div className="max-w-4xl space-y-6">
      <PageTitle title="Admin" />
      <Invites />
      <People />
      <Services />
      <Sectors />
      <OptOuts />
    </div>
  );
}
