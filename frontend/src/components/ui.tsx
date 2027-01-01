import { Shield } from 'lucide-react';
import { useId, type ComponentProps, type ReactNode } from 'react';

export function LoadingSpinner() {
  return (
    <div
      role="status"
      aria-label="Loading"
      className="w-10 h-10 border-4 rounded-full animate-spin"
      style={{ borderColor: 'var(--border)', borderTopColor: 'var(--primary)' }}
    />
  );
}

export function ErrorNote({ error }: { error: Error | null }) {
  if (!error) return null;
  return (
    <p
      role="alert"
      className="px-4 py-3 rounded-lg text-sm font-semibold"
      style={{ background: 'var(--danger-light)', color: 'var(--danger)' }}
    >
      {error.message}
    </p>
  );
}

const labelClass = 'block text-xs font-bold mb-1.5';

export function Field({
  label,
  hint,
  ...input
}: { label: string; hint?: string } & ComponentProps<'input'>) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className={labelClass}>{label}</label>
      <input
        id={id}
        className="input-field"
        aria-describedby={hint ? `${id}-hint` : undefined}
        {...input}
      />
      {hint && <p id={`${id}-hint`} className="text-xs text-muted mt-1">{hint}</p>}
    </div>
  );
}

export function SelectField({ label, ...select }: { label: string } & ComponentProps<'select'>) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className={labelClass}>{label}</label>
      <select id={id} className="input-field" {...select} />
    </div>
  );
}

export function PageTitle({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div>
      <h1 className="text-2xl sm:text-3xl">{title}</h1>
      <p className="text-sm text-muted mt-1">{children}</p>
    </div>
  );
}

export function Brand({ light = false }: { light?: boolean }) {
  return (
    <span className="flex items-center gap-3">
      <span
        className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0"
        style={{ background: 'linear-gradient(135deg, #F2A22F, #D4871A)' }}
      >
        <Shield className="text-white" size={20} aria-hidden />
      </span>
      <span>
        <span
          className="block font-extrabold text-sm"
          style={{ color: light ? '#fff' : 'var(--text)' }}
        >
          IntelSync AI
        </span>
        <span
          className="block text-[11px] font-semibold"
          style={{ color: light ? 'rgba(255,255,255,0.65)' : 'var(--muted)' }}
        >
          SEPC lead verification
        </span>
      </span>
    </span>
  );
}
