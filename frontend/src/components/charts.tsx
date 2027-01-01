import type { CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import type { Count } from '../lib/api';
import { count } from '../lib/format';

/** Horizontal bars with their values written out, so no axis is needed. */
export function BarList({ items, href }: { items: Count[]; href: (item: Count) => string }) {
  const largest = Math.max(1, ...items.map((item) => item.count));
  return (
    <ul className="-mx-2">
      {items.map((item, i) => (
        <li key={item.id}>
          <Link
            to={href(item)}
            className="row-hover grid grid-cols-[minmax(0,17rem)_1fr_2.5rem] max-sm:grid-cols-[minmax(0,1fr)_2.5rem] gap-x-4 items-center rounded-lg px-2 py-1.5"
          >
            <span className="text-sm truncate" title={item.label}>{item.label}</span>
            <span className="max-sm:order-3 max-sm:col-span-2 max-sm:mt-1 h-3">
              <span
                className="grow block h-full rounded-r-[4px] bg-[var(--bar)]"
                style={{ width: `${Math.max(1.5, (item.count / largest) * 100)}%`, '--i': i } as CSSProperties}
              />
            </span>
            <span className="text-sm font-semibold tabular-nums text-right">{count(item.count)}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export interface Segment {
  id: string;
  label: string;
  count: number;
  color: string;
  href: string;
}

/** One bar split into parts, with every part named and counted below it. */
export function Split({ segments }: { segments: Segment[] }) {
  const total = segments.reduce((sum, s) => sum + s.count, 0);
  return (
    <div>
      <div className="flex gap-0.5 h-3.5 rounded overflow-hidden" aria-hidden>
        {segments.filter((s) => s.count > 0).map((s) => (
          <span
            key={s.id}
            title={`${s.label}: ${count(s.count)}`}
            style={{ flexGrow: s.count, background: s.color, minWidth: 4 }}
          />
        ))}
        {total === 0 && <span className="flex-1 bg-surface-2" />}
      </div>
      <ul className="mt-4 space-y-0.5 -mx-2">
        {segments.map((s) => (
          <li key={s.id}>
            <Link to={s.href} className="row-hover flex items-center gap-2.5 px-2 py-1 rounded-lg text-sm">
              <span className="size-2.5 rounded-[3px] shrink-0" style={{ background: s.color }} />
              {s.label}
              <span className="ml-auto font-semibold tabular-nums">{count(s.count)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
