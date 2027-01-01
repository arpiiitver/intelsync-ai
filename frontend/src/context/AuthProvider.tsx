import { useQuery, useQueryClient } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { api, ApiError, type User } from '../lib/api';
import { AuthContext } from './auth';

async function fetchMe(): Promise<User | null> {
  try {
    return await api<User>('/auth/me');
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const { data, isPending, error } = useQuery({
    queryKey: ['me'],
    queryFn: fetchMe,
    staleTime: Infinity,
  });

  // Both clear the cache so one person never sees data loaded for another.
  const signedIn = (user: User) => {
    queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== 'me' });
    queryClient.setQueryData(['me'], user);
  };
  const logout = async () => {
    await api('/auth/logout', 'POST');
    queryClient.setQueryData(['me'], null);
    queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== 'me' });
  };

  return (
    <AuthContext value={{ user: data ?? null, loading: isPending, error, signedIn, logout }}>
      {children}
    </AuthContext>
  );
}
