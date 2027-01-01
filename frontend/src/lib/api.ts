export type Role = 'admin' | 'analyst' | 'viewer';

export interface User {
  id: string;
  email: string;
  name: string;
  designation: string | null;
  role: Role;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface Invite {
  id: string;
  email: string;
  role: Role;
  created_at: string;
  expires_at: string;
}

export interface SingleUseLink {
  link: string;
  expires_at: string;
}

export interface Sector {
  id: number;
  slug: string;
  name: string;
  service_code: string | null;
  description: string;
  position: number;
  is_active: boolean;
}

export type SectorWithCount = Sector & { company_count: number };

export type Freshness = 'never' | 'fresh' | 'due' | 'stale';
export type AiAdoption = 'unknown' | 'none_found' | 'uses_ai' | 'ai_specialist';
export type CompanyStatus = 'unknown' | 'active' | 'inactive' | 'acquired';
export type ContactStatus = 'published' | 'verified' | 'risky' | 'guessed' | 'invalid';
export type JobStatus = 'queued' | 'running' | 'succeeded' | 'partial' | 'failed';

export interface Company {
  id: string;
  name: string;
  website_url: string | null;
  website_domain: string | null;
  country: string | null;
  city: string | null;
  status: CompanyStatus;
  ai_adoption: AiAdoption;
  created_at: string;
  last_enriched_at: string | null;
  freshness: Freshness;
  sectors: {
    sector: Sector;
    is_primary: boolean;
    assigned_by: 'ai' | 'human';
    confidence: number | null;
    reason: string | null;
  }[];
}

export interface CompanyListItem extends Company {
  contact: {
    name: string;
    title: string;
    email: string | null;
    email_status: ContactStatus | null;
  } | null;
  job_status: JobStatus | null;
}

export interface Proof {
  source: 'website' | 'registry' | 'news' | 'search' | 'provider' | 'manual';
  url: string | null;
  quote: string;
  checked_at: string;
  confidence: number;
  by_person: boolean;
  outdated: boolean;
}

export interface Contact {
  id: string;
  kind: 'email' | 'phone';
  value: string;
  status: ContactStatus;
  checked_at: string | null;
  proof: Proof | null;
}

export interface Person {
  position_id: string;
  name: string;
  title: string;
  rank: number | null;
  is_current: boolean;
  linkedin_url: string | null;
  last_verified_at: string | null;
  proof: Proof | null;
  contacts: Contact[];
}

export interface Job {
  id: string;
  status: JobStatus;
  stage: string | null;
  error: string | null;
  log: { stage: string; state: string; message: string }[];
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface CompanyDetail extends Company {
  legal_name: string | null;
  registration_number: string | null;
  address: string | null;
  description: string | null;
  founded_year: number | null;
  employee_range: string | null;
  linkedin_url: string | null;
  proofs: Record<string, Proof | undefined>;
  notes: { field: string; value: string; proof: Proof }[];
  people: Person[];
  former_people: Person[];
  contacts: Contact[];
  open_reviews: number;
  job: Job | null;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
}

export type CompanyPage = Page<CompanyListItem> & { pages: number };

export interface Review {
  id: string;
  kind: 'sector' | 'value' | 'person' | 'departure';
  reason: string;
  created_at: string;
  company_id: string;
  company_name: string;
  field: string;
  proposed: string;
  current: string | null;
  person_name: string | null;
  proof: Proof;
}

export interface Alert {
  id: string;
  severity: 'info' | 'warning' | 'critical';
  message: string;
  created_at: string;
  resolved_at: string | null;
  company_id: string;
  company_name: string;
}

export interface Count {
  id: string;
  label: string;
  count: number;
}

export interface Stats {
  companies: number;
  with_contact: number;
  with_verified_email: number;
  pending_reviews: number;
  open_alerts: number;
  sectors: Count[];
  ai_adoption: Count[];
  freshness: Count[];
}

export type Activity = Job & { company_id: string; company_name: string };

export interface System {
  ai: string[];
  web_search: boolean;
  email_checks: boolean;
  browser: boolean;
  recheck_days: number;
  waiting: number;
  running: number;
  worker_seems_off: boolean;
}

export interface Change {
  id: string;
  field: string;
  old_value: string | null;
  new_value: string | null;
  detected_at: string;
}

export interface Candidate {
  name: string;
  domain: string;
  snippet: string;
  known: boolean;
}

export interface ImportResult {
  added: number;
  duplicates: number;
  problems: string[];
}

export interface Suppression {
  id: string;
  kind: string;
  reason: string | null;
  created_at: string;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** FastAPI sends a string for our own errors and a list for validation errors. */
function readDetail(body: unknown): string | null {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const first = detail[0] as { msg?: string; loc?: unknown[] } | undefined;
    if (first?.msg) {
      const field = String(first.loc?.at(-1) ?? '').replaceAll('_', ' ');
      return `${field ? `${field}: ` : ''}${first.msg.replace(/^Value error, /, '')}`;
    }
  }
  return null;
}

export async function api<T = void>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: {
        'X-IntelSync-Client': 'web',
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, 'Cannot reach the server. Check your connection and try again.');
  }
  if (response.status === 204) return undefined as T;
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(
      response.status,
      readDetail(data) ?? 'Something went wrong on the server. Please try again.',
    );
  }
  return data as T;
}
