import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { ErrorNote, Field, LoadingSpinner, PageTitle, SelectField } from '../components/ui';
import { useAuth } from '../context/auth';
import {
  api,
  type Invite,
  type Role,
  type SectorWithCount,
  type SingleUseLink,
  type User,
} from '../lib/api';

const ROLES: { value: Role; label: string }[] = [
  { value: 'viewer', label: 'Viewer: read only' },
  { value: 'analyst', label: 'Analyst: also add companies' },
  { value: 'admin', label: 'Admin: also manage people and sectors' },
];

const when = (iso: string) =>
  new Date(iso).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });

const divider = { borderTop: '1px solid var(--border)' };

/** Runs a change, then reloads the list it affects. */
function useChange<Input, Output>(key: string, run: (input: Input) => Promise<Output>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [key] }),
  });
}

function LinkBox({ label, value }: { label: string; value: SingleUseLink }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="p-4 rounded-lg space-y-2" style={{ background: 'var(--success-light)' }}>
      <p className="text-sm font-bold">{label}</p>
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
          className="input-field"
        />
        <button
          type="button"
          className="btn-secondary shrink-0"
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
  const create = useChange('invites', async (input: { email: string; role: Role }) => ({
    ...(await api<SingleUseLink>('/invites', 'POST', input)),
    email: input.email,
  }));
  const cancel = useChange('invites', (id: string) => api(`/invites/${id}`, 'DELETE'));
  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate({ email, role }, { onSuccess: () => setEmail('') });
  };

  return (
    <section className="card p-5 space-y-4">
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
        <button type="submit" disabled={create.isPending} className="btn-primary">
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
                className="underline text-danger"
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
  const update = useChange('users', ({ id, ...body }: { id: string } & Partial<User>) =>
    api<User>(`/users/${id}`, 'PATCH', body),
  );
  const reset = useMutation({
    mutationFn: async (user: User) => ({
      ...(await api<SingleUseLink>(`/users/${user.id}/reset-link`, 'POST')),
      email: user.email,
    }),
  });

  return (
    <section className="card p-5 space-y-4">
      <h2 className="text-lg">People</h2>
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
              <span className="font-bold block">
                {user.name}
                {user.id === me?.id && ' (you)'}
                {!user.is_active && ' (deactivated)'}
              </span>
              <span className="text-muted">
                {[user.email, user.designation].filter(Boolean).join(' · ')}
              </span>
            </span>
            {user.id === me?.id ? (
              <span className="text-muted">{user.role}</span>
            ) : (
              <span className="flex flex-wrap items-center gap-3">
                <select
                  aria-label={`Role for ${user.email}`}
                  className="input-field !w-auto !py-1.5"
                  value={user.role}
                  disabled={update.isPending}
                  onChange={(e) => update.mutate({ id: user.id, role: e.target.value as Role })}
                >
                  {ROLES.map((r) => <option key={r.value} value={r.value}>{r.value}</option>)}
                </select>
                {user.is_active && (
                  <button
                    type="button"
                    className="underline"
                    disabled={reset.isPending}
                    onClick={() => reset.mutate(user)}
                  >
                    Reset password<span className="sr-only"> for {user.email}</span>
                  </button>
                )}
                <button
                  type="button"
                  className="underline"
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
  const sectors = useQuery({
    queryKey: ['sectors'],
    queryFn: () => api<SectorWithCount[]>('/sectors'),
  });
  const create = useChange('sectors', (input: string) => api('/sectors', 'POST', { name: input }));
  const update = useChange('sectors', ({ id, ...body }: { id: number; is_active: boolean }) =>
    api(`/sectors/${id}`, 'PATCH', body),
  );
  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate(name, { onSuccess: () => setName('') });
  };

  return (
    <section className="card p-5 space-y-4">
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
        <button type="submit" disabled={create.isPending} className="btn-secondary">Add</button>
      </form>
    </section>
  );
}

export default function Admin() {
  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <PageTitle title="Admin">People who can sign in, and the sectors companies belong to.</PageTitle>
      <Invites />
      <People />
      <Sectors />
    </div>
  );
}
