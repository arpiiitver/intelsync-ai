import { ExternalLink } from 'lucide-react';
import { useId, useRef } from 'react';
import type { Proof } from '../lib/api';
import { ago, day } from '../lib/format';

const SOURCE: Record<Proof['source'], string> = {
  website: 'Company website',
  registry: 'Company registry',
  news: 'News',
  search: 'Web search result',
  provider: 'Email checking service',
  manual: 'Entered by hand',
};

const host = (url: string) => {
  try {
    const { hostname, pathname } = new URL(url);
    return hostname.replace(/^www\./, '') + (pathname === '/' ? '' : pathname);
  } catch {
    return url;
  }
};

/** The words a value came from, and a link to where they were read. */
export function ProofBody({ proof }: { proof: Proof }) {
  return (
    <div className="space-y-2.5 text-left">
      <p className="quote">
        {proof.source === 'manual' ? proof.quote : <mark>{proof.quote}</mark>}
      </p>
      <div className="text-xs text-muted space-y-1">
        <p>
          {SOURCE[proof.source]}, read <time dateTime={proof.checked_at} title={day(proof.checked_at)}>{ago(proof.checked_at)}</time>
        </p>
        {proof.url && (
          <a href={proof.url} target="_blank" rel="noopener noreferrer" className="link inline-flex items-center gap-1 max-w-full">
            <span className="truncate">{host(proof.url)}</span>
            <ExternalLink size={12} className="shrink-0" aria-label="(opens in a new tab)" />
          </a>
        )}
        {proof.by_person && proof.source !== 'manual' && <p className="text-good font-semibold">Confirmed by a person</p>}
        {proof.outdated && <p className="text-warn font-semibold">This is old enough to need checking again.</p>}
      </div>
    </div>
  );
}

/** The quotation mark beside a value. Opens the proof. */
export default function ProofMark({ proof, of }: { proof: Proof | null | undefined; of: string }) {
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  if (!proof) return null;

  const place = () => {
    const anchor = button.current?.getBoundingClientRect();
    const box = panel.current;
    if (!anchor || !box) return;
    const width = Math.min(352, window.innerWidth - 32);
    const left = Math.max(16, Math.min(anchor.left - 24, window.innerWidth - width - 16));
    const below = anchor.bottom + 8;
    const height = box.offsetHeight;
    const flip = below + height > window.innerHeight - 8 && anchor.top > height + 16;
    box.style.left = `${left}px`;
    box.style.top = `${flip ? anchor.top - height - 8 : below}px`;
    box.style.transformOrigin = `${anchor.left + anchor.width / 2 - left}px ${flip ? '100%' : '0'}`;
  };

  return (
    <span className="proof-wrap no-print">
      <button
        ref={button}
        type="button"
        popoverTarget={id}
        className="proof-mark"
        data-person={proof.by_person}
        aria-label={`Show the proof for ${of}`}
      >
        <span aria-hidden>”</span>
      </button>
      <div
        ref={panel}
        id={id}
        popover="auto"
        className="pop font-normal whitespace-normal"
        onToggle={(event) => {
          if (event.nativeEvent.newState === 'open') place();
        }}
      >
        <ProofBody proof={proof} />
      </div>
    </span>
  );
}
