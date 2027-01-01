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

export interface Company {
  id: string;
  name: string;
  website_url: string | null;
  website_domain: string | null;
  country: string | null;
  created_at: string;
  last_enriched_at: string | null;
  sectors: { sector: Sector; is_primary: boolean }[];
}

export interface CompanyPage {
  items: Company[];
  total: number;
  page: number;
  pages: number;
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
