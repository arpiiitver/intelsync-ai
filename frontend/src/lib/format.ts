import type { AiAdoption, CompanyStatus, ContactStatus, Freshness, Job } from './api';

export const count = (n: number) => n.toLocaleString('en-IN');

export const plural = (n: number, one: string, many = `${one}s`) =>
  `${count(n)} ${n === 1 ? one : many}`;

export const day = (iso: string) =>
  new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });

export const dayAndTime = (iso: string) =>
  new Date(iso).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });

const relative = new Intl.RelativeTimeFormat('en', { numeric: 'auto' });

export function ago(iso: string): string {
  const seconds = (Date.parse(iso) - Date.now()) / 1000;
  const steps: [Intl.RelativeTimeFormatUnit, number][] = [
    ['year', 31_536_000], ['month', 2_592_000], ['day', 86_400], ['hour', 3600], ['minute', 60],
  ];
  for (const [unit, size] of steps) {
    if (Math.abs(seconds) >= size) return relative.format(Math.trunc(seconds / size), unit);
  }
  return 'just now';
}

const regions = new Intl.DisplayNames('en', { type: 'region' });

export function countryName(code: string): string {
  try {
    return regions.of(code) ?? code;
  } catch {
    return code;
  }
}

export const fieldName = (field: string) => {
  const names: Record<string, string> = {
    website_domain: 'Website',
    primary_sector: 'Main sector',
    employee_range: 'Employees',
    founded_year: 'Founded',
    registration_number: 'Registration number',
    linkedin_url: 'LinkedIn',
    ai_adoption: 'AI use',
    title: 'Job title',
    is_current: 'Left the company',
    listed: 'No longer listed',
  };
  const plain = field.replaceAll('_', ' ');
  return names[field] ?? plain.charAt(0).toUpperCase() + plain.slice(1);
};

export type Tone = 'good' | 'warn' | 'bad' | 'info' | 'plain';

export const FRESHNESS: Record<Freshness, { label: string; tone: Tone }> = {
  fresh: { label: 'Up to date', tone: 'good' },
  due: { label: 'Due a check', tone: 'warn' },
  stale: { label: 'Out of date', tone: 'bad' },
  never: { label: 'Not researched', tone: 'plain' },
};

export const EMAIL_STATUS: Record<ContactStatus, { label: string; tone: Tone; help: string }> = {
  verified: { label: 'Verified', tone: 'good', help: 'The mail server confirmed this address.' },
  published: { label: 'Published', tone: 'info', help: 'Printed on a page we read, but not tested.' },
  risky: { label: 'Uncertain', tone: 'warn', help: 'Tested, but the mail server gave no clear answer.' },
  guessed: {
    label: 'Guess',
    tone: 'warn',
    help: 'Built from the pattern of another address at this company. Never tested.',
  },
  invalid: { label: 'Does not work', tone: 'bad', help: 'The mail server rejected this address.' },
};

export const AI_USE: Record<AiAdoption, string> = {
  unknown: 'Not checked',
  none_found: 'No sign of AI use',
  uses_ai: 'Uses AI',
  ai_specialist: 'AI specialist',
};

export const STATUS: Record<CompanyStatus, { label: string; tone: Tone }> = {
  active: { label: 'Trading', tone: 'good' },
  inactive: { label: 'Closed', tone: 'bad' },
  acquired: { label: 'Acquired', tone: 'warn' },
  unknown: { label: 'Status unknown', tone: 'plain' },
};

export const isOpen = (job: Job | null | undefined) =>
  job?.status === 'queued' || job?.status === 'running';
