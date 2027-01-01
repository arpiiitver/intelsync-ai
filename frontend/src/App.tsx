import {
  MutationCache,
  QueryCache,
  QueryClient,
  QueryClientProvider,
} from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import ErrorBoundary from './components/ErrorBoundary';
import Layout from './components/Layout';
import { ErrorNote, LoadingSpinner } from './components/ui';
import { useAuth } from './context/auth';
import { AuthProvider } from './context/AuthProvider';
import { ThemeProvider } from './context/ThemeProvider';
import { ApiError } from './lib/api';
import AddCompanies from './pages/AddCompanies';
import Admin from './pages/Admin';
import Alerts from './pages/Alerts';
import Companies from './pages/Companies';
import CompanyProfile from './pages/CompanyProfile';
import Dashboard from './pages/Dashboard';
import LandingPage from './pages/LandingPage';
import Login from './pages/Login';
import Reviews from './pages/Reviews';
import SetPassword from './pages/SetPassword';

/** When a session ends, any failed request sends the person back to the sign-in page. */
function onError(error: Error) {
  if (error instanceof ApiError && error.status === 401 && queryClient.getQueryData(['me'])) {
    queryClient.setQueryData(['me'], null);
  }
}

const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError }),
  mutationCache: new MutationCache({ onError }),
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: (count, error) =>
        count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
    },
  },
});

function Gate({ allow, children }: { allow: 'guest' | 'user' | 'editor' | 'admin'; children: ReactNode }) {
  const { user, loading, error } = useAuth();
  if (loading || error) {
    return (
      <div className="flex items-center justify-center min-h-screen p-6">
        {error ? <ErrorNote error={error} /> : <LoadingSpinner />}
      </div>
    );
  }
  if (allow === 'guest') return user ? <Navigate to="/dashboard" replace /> : children;
  if (!user) return <Navigate to="/login" replace />;
  if (allow === 'editor' && user.role === 'viewer') return <Navigate to="/dashboard" replace />;
  if (allow === 'admin' && user.role !== 'admin') return <Navigate to="/dashboard" replace />;
  return children;
}

export default function App() {
  return (
    <ErrorBoundary>
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/" element={<Gate allow="guest"><LandingPage /></Gate>} />
              <Route path="/login" element={<Gate allow="guest"><Login /></Gate>} />
              <Route path="/accept-invite" element={<SetPassword key="invite" mode="invite" />} />
              <Route path="/reset-password" element={<SetPassword key="reset" mode="reset" />} />
              <Route path="/dashboard" element={<Gate allow="user"><Layout /></Gate>}>
                <Route index element={<Dashboard />} />
                <Route path="companies" element={<Companies />} />
                <Route path="companies/:id" element={<CompanyProfile />} />
                <Route path="add" element={<Gate allow="editor"><AddCompanies /></Gate>} />
                <Route path="reviews" element={<Reviews />} />
                <Route path="alerts" element={<Alerts />} />
                <Route path="admin" element={<Gate allow="admin"><Admin /></Gate>} />
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </ThemeProvider>
    </QueryClientProvider>
    </ErrorBoundary>
  );
}
