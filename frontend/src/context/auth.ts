import { createContext, useContext } from 'react';
import type { User } from '../lib/api';

export interface Auth {
  user: User | null;
  loading: boolean;
  /** Set when we could not find out whether the person is signed in. */
  error: Error | null;
  signedIn: (user: User) => void;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<Auth | null>(null);

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error('useAuth must be used inside AuthProvider');
  return auth;
}
