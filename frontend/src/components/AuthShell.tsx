import { lazy, Suspense, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import ThemeToggle from './ThemeToggle';
import { Brand } from './ui';

const Globe = lazy(() => import('./Globe'));

interface Props {
  title: string;
  subtitle: string;
  children: ReactNode;
}

export default function AuthShell({ title, subtitle, children }: Props) {
  return (
    <div className="min-h-dvh grid lg:grid-cols-[1.15fr_1fr]">
      <div className="hidden lg:flex flex-col overflow-hidden bg-night text-white">
        <div className="p-12 pb-0">
          <Link to="/"><Brand light /></Link>
          <p className="text-[2.5rem] leading-[1.08] font-[650] tracking-[-0.03em] mt-10 max-w-[13ch]">
            The right contact, with proof.
          </p>
        </div>
        <div className="relative flex-1 min-h-72">
          <div className="absolute inset-0 bottom-4">
            <Suspense fallback={null}><Globe className="w-full h-full" /></Suspense>
          </div>
        </div>
      </div>
      <main className="relative flex items-center justify-center px-6 sm:px-12 py-24">
        <div className="absolute inset-x-0 top-0 p-6 sm:px-12 sm:py-10 flex items-center justify-between lg:justify-end text-muted">
          <Link to="/" className="lg:hidden text-ink"><Brand /></Link>
          <ThemeToggle />
        </div>
        <div className="w-full max-w-sm">
          <h1 className="text-[2rem] mb-1.5">{title}</h1>
          <p className="text-muted mb-8">{subtitle}</p>
          {children}
        </div>
      </main>
    </div>
  );
}
