import { useMutation } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import AuthShell from '../components/AuthShell';
import { ErrorNote, Field } from '../components/ui';
import { useAuth } from '../context/auth';
import { api, type User } from '../lib/api';

export default function Login() {
  const { signedIn } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const login = useMutation({
    mutationFn: () => api<User>('/auth/login', 'POST', { email, password }),
    onSuccess: signedIn, // the route guard then opens the dashboard
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    login.mutate();
  };

  return (
    <AuthShell title="Sign in" subtitle="Use the account your administrator invited you to.">
      <form onSubmit={submit} className="space-y-5">
        <ErrorNote error={login.error} />
        <Field
          label="Email"
          type="email"
          autoComplete="username"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <Field
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <button type="submit" disabled={login.isPending} className="btn btn-primary w-full">
          {login.isPending ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
      <p className="text-sm text-muted mt-8">
        No account, or forgot your password? Ask an administrator for a link.
      </p>
    </AuthShell>
  );
}
