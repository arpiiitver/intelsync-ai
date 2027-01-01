import { useEffect, useId, useRef, type ComponentProps, type ReactNode } from 'react';
import type { Tone } from '../lib/format';

export function LoadingSpinner() {
  return (
    <div role="status" aria-label="Loading" className="space-y-3 w-full max-w-xl">
      {[70, 100, 85].map((width) => (
        <div key={width} className="skeleton h-5" style={{ width: `${width}%` }} />
      ))}
    </div>
  );
}

export function ErrorNote({ error }: { error: Error | null | undefined }) {
  if (!error) return null;
  return (
    <p role="alert" className="px-4 py-3 rounded-lg text-sm font-medium bg-bad-soft text-bad">
      {error.message}
    </p>
  );
}

const labelClass = 'block text-[0.8125rem] font-semibold mb-1.5';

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
        className="input"
        aria-describedby={hint ? `${id}-hint` : undefined}
        {...input}
      />
      {hint && <p id={`${id}-hint`} className="text-xs text-muted mt-1.5">{hint}</p>}
    </div>
  );
}

export function TextField({
  label,
  hint,
  ...area
}: { label: string; hint?: string } & ComponentProps<'textarea'>) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className={labelClass}>{label}</label>
      <textarea
        id={id}
        className="input"
        aria-describedby={hint ? `${id}-hint` : undefined}
        {...area}
      />
      {hint && <p id={`${id}-hint`} className="text-xs text-muted mt-1.5">{hint}</p>}
    </div>
  );
}

export function SelectField({ label, ...select }: { label: string } & ComponentProps<'select'>) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className={labelClass}>{label}</label>
      <select id={id} className="input" {...select} />
    </div>
  );
}

export function PageTitle({
  title,
  children,
  actions,
}: {
  title: string;
  children?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-4">
      <div className="min-w-0">
        <h1 className="text-[1.75rem] sm:text-[2rem]">{title}</h1>
        {children && <p className="text-muted mt-1.5 max-w-[65ch]">{children}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2 no-print">{actions}</div>}
    </div>
  );
}

const TONES: Record<Tone, string> = {
  good: 'bg-good-soft text-good',
  warn: 'bg-warn-soft text-warn',
  bad: 'bg-bad-soft text-bad',
  info: 'bg-[var(--info-soft)] text-link',
  plain: 'bg-surface-2 text-muted',
};

export function Badge({
  tone = 'plain',
  children,
  title,
}: {
  tone?: Tone;
  children: ReactNode;
  title?: string;
}) {
  return <span className={`badge ${TONES[tone]}`} title={title}>{children}</span>;
}

export function Empty({
  title,
  children,
  action,
}: {
  title: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="card px-6 py-14 text-center">
      <h2 className="text-lg">{title}</h2>
      <p className="text-muted mt-2 max-w-[46ch] mx-auto">{children}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

/** A modal dialog. The browser traps focus and closes it on Escape. */
export function Dialog({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className="sheet"
      aria-labelledby={id}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onPointerDown={(event) => {
        if (event.target === event.currentTarget) {
          const box = event.currentTarget.getBoundingClientRect();
          const inside =
            event.clientX >= box.left && event.clientX <= box.right &&
            event.clientY >= box.top && event.clientY <= box.bottom;
          if (!inside) onClose();
        }
      }}
    >
      <h2 id={id} className="text-xl mb-4">{title}</h2>
      {children}
    </dialog>
  );
}

export function Brand({ light = false }: { light?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <img src="/favicon.svg" alt="" width={34} height={34} className={light ? 'ring-1 ring-white/15 rounded-lg' : ''} />
      <span className={`font-[650] text-[1.0625rem] tracking-[-0.02em] ${light ? 'text-white' : ''}`}>
        IntelSync
      </span>
    </span>
  );
}
