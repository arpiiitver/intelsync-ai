import { useMutation, useQuery } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import AuthShell from '../components/AuthShell';
import { ErrorNote, Field, LoadingSpinner } from '../components/ui';
import { useAuth } from '../context/auth';
import { api, type Role, type User } from '../lib/api';

/** Opened from a single-use link: joins with an invitation, or resets a password. */
export default function SetPassword({ mode }: { mode: 'invite' | 'reset' }) {
  const { signedIn } = useAuth();
  const navigate = useNavigate();
  const [token] = useState(() => window.location.hash.slice(1));
  const [name, setName] = useState('');
  const [designation, setDesignation] = useState('');
  const [password, setPassword] = useState('');
  const [repeat, setRepeat] = useState('');
  const isInvite = mode === 'invite';

  const [used, setUsed] = useState(false);
  const invite = useQuery({
    queryKey: ['invite-details', token],
    queryFn: () =>
      api<{ email: string; role: Role }>('/auth/invite-details', 'POST', { token }),
    // Asking again once the link is used would briefly show it as invalid.
    enabled: isInvite && token !== '' && !used,
    retry: false,
  });
  const save = useMutation({
    mutationFn: async () => {
      if (password !== repeat) throw new Error('The two passwords do not match.');
      if (!isInvite) return api('/auth/reset-password', 'POST', { token, password });
      const body = { token, name, designation: designation.trim() || null, password };
      const user = await api<User>('/auth/accept-invite', 'POST', body);
      setUsed(true);
      signedIn(user);
    },
    onSuccess: () => navigate(isInvite ? '/dashboard' : '/login', { replace: true }),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };

  const title = isInvite ? 'Create your account' : 'Choose a new password';
  const linkError = token ? invite.error : new Error('This link is incomplete.');
  if (linkError || (isInvite && invite.isPending && !used)) {
    return (
      <AuthShell title={title} subtitle="">
        {linkError ? <ErrorNote error={linkError} /> : <LoadingSpinner />}
        <p className="mt-6 text-sm"><Link to="/login" className="underline">Go to sign in</Link></p>
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title={title}
      subtitle={
        invite.data
          ? `For ${invite.data.email}, joining as ${invite.data.role}.`
          : 'You will be signed out on all devices.'
      }
    >
      <form onSubmit={submit} className="space-y-5">
        <ErrorNote error={save.error} />
        {isInvite && (
          <>
            <Field
              label="Full name"
              autoComplete="name"
              required
              maxLength={200}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <Field
              label="Designation (optional)"
              autoComplete="organization-title"
              maxLength={200}
              value={designation}
              onChange={(e) => setDesignation(e.target.value)}
            />
          </>
        )}
        <Field
          label="Password"
          hint="At least 12 characters. A short sentence works well."
          type="password"
          autoComplete="new-password"
          required
          minLength={12}
          maxLength={200}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <Field
          label="Repeat password"
          type="password"
          autoComplete="new-password"
          required
          value={repeat}
          onChange={(e) => setRepeat(e.target.value)}
        />
        <button type="submit" disabled={save.isPending} className="btn btn-primary w-full">
          {save.isPending ? 'Saving…' : isInvite ? 'Create account' : 'Save password'}
        </button>
      </form>
    </AuthShell>
  );
}
