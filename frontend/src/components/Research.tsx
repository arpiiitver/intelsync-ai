import { Check, CircleAlert, Minus } from 'lucide-react';
import type { Job } from '../lib/api';
import { ago, isOpen } from '../lib/format';

const STAGES: [id: string, label: string][] = [
  ['website', 'Find the website'],
  ['reading', 'Read its pages'],
  ['news', 'Look for news'],
  ['facts', 'Record the facts'],
  ['people', 'Find the people'],
  ['contacts', 'Collect contact details'],
  ['emails', 'Check emails'],
];

const SUMMARY: Record<Job['status'], string> = {
  queued: 'Waiting for its turn',
  running: 'Under way',
  succeeded: 'Finished',
  partial: 'Finished, but some steps failed',
  failed: 'Stopped. Earlier details were kept.',
};

/** What the latest research run did, step by step. */
export default function Research({ job }: { job: Job }) {
  const done = new Map(job.log.map((entry) => [entry.stage, entry]));
  return (
    <div aria-live="polite">
      <p className="text-sm text-muted mb-4">
        {SUMMARY[job.status]}, {ago(job.finished_at ?? job.started_at ?? job.created_at)}
      </p>
      <ol className="space-y-3">
        {STAGES.map(([id, label]) => {
          const entry = done.get(id);
          const active = job.stage === id;
          if (!entry && !isOpen(job)) return null;
          return (
            <li key={id} className="grid grid-cols-[1.25rem_1fr] gap-x-2.5 text-sm">
              <span className="grid place-items-center h-5">
                {entry?.state === 'done' ? (
                  <Check size={16} className="text-good" aria-label="Done" />
                ) : entry ? (
                  <CircleAlert size={16} className="text-warn" aria-label="Failed" />
                ) : active ? (
                  <span className="live-dot" role="img" aria-label="Under way" />
                ) : (
                  <Minus size={14} className="text-line-strong" aria-label="Not started" />
                )}
              </span>
              <span className={entry || active ? '' : 'text-muted'}>
                <span className="font-medium">{label}</span>
                {entry && <span className="block text-muted text-[0.8125rem]">{entry.message}</span>}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
