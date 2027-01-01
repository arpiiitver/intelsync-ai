import type { ReactNode } from 'react';
import ThemeToggle from './ThemeToggle';
import { Brand } from './ui';

interface Props {
  title: string;
  subtitle: string;
  children: ReactNode;
}

export default function AuthShell({ title, subtitle, children }: Props) {
  return (
    <div className="min-h-screen flex bg-page">
      <div
        className="hidden lg:flex lg:w-2/5 flex-col justify-between p-12"
        style={{ background: 'linear-gradient(160deg, #011E3E 0%, #013264 60%, #02438A 100%)' }}
      >
        <Brand light />
        <div>
          <p className="text-3xl font-extrabold text-white leading-tight mb-4">
            The right contact, with proof.
          </p>
          <p className="text-sm" style={{ color: 'rgba(255,255,255,0.7)' }}>
            Company and contact records for SEPC&apos;s service sectors.
          </p>
        </div>
        <p className="text-xs" style={{ color: 'rgba(255,255,255,0.6)' }}>
          Services Export Promotion Council
        </p>
      </div>
      <main className="flex-1 flex items-center justify-center p-6 sm:p-12">
        <div className="w-full max-w-md">
          <div className="flex items-center justify-between lg:justify-end mb-8">
            <span className="lg:hidden"><Brand /></span>
            <ThemeToggle />
          </div>
          <h1 className="text-3xl mb-1">{title}</h1>
          <p className="text-sm text-muted mb-8">{subtitle}</p>
          {children}
        </div>
      </main>
    </div>
  );
}
