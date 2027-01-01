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
      <div className="hidden lg:block relative overflow-hidden bg-night text-white">
        <div className="absolute inset-0 flex items-center">
          <Suspense fallback={null}>
            <Globe className="w-full h-full translate-x-[12%] translate-y-[14%] scale-[1.15]" />
          </Suspense>
        </div>
        <div className="relative p-12 pointer-events-none">
          <span className="pointer-events-auto"><Link to="/"><Brand light /></Link></span>
          <p className="text-[2.5rem] leading-[1.08] font-[650] tracking-[-0.03em] mt-16 max-w-[13ch]">
            The right contact, with proof.
          </p>
        </div>
      </div>
      <main className="flex items-center justify-center p-6 sm:p-12">
        <div className="w-full max-w-sm">
          <div className="flex items-center justify-between lg:justify-end mb-12 text-muted">
            <Link to="/" className="lg:hidden text-ink"><Brand /></Link>
            <ThemeToggle />
          </div>
          <h1 className="text-[2rem] mb-1.5">{title}</h1>
          <p className="text-muted mb-8">{subtitle}</p>
          {children}
        </div>
      </main>
    </div>
  );
}
