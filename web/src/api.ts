import { errorMessage } from './format';

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

const TOKEN_KEY = 'insurance.session';

export interface Session {
  token: string;
  role: 'CUSTOMER' | 'ADMIN' | 'UNDERWRITER';
  userId: string;
  email: string;
}

function readSession(): Session | null {
  try {
    const raw = sessionStorage.getItem(TOKEN_KEY);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

let session: Session | null = typeof sessionStorage === 'undefined' ? null : readSession();
let onUnauthorized: () => void = () => {};

export const auth = {
  get: () => session,
  set(s: Session | null) {
    session = s;
    try {
      if (s) sessionStorage.setItem(TOKEN_KEY, JSON.stringify(s));
      else sessionStorage.removeItem(TOKEN_KEY);
    } catch {
      /* storage unavailable: keep the session in memory only */
    }
  },
  onUnauthorized(fn: () => void) {
    onUnauthorized = fn;
  },
};

type FetchLike = typeof fetch;
let fetcher: FetchLike = (...args) => fetch(...args);
export const setFetcher = (f: FetchLike) => {
  fetcher = f;
};

async function request<T>(method: string, path: string, body?: unknown, headers: Record<string, string> = {}): Promise<T> {
  const h: Record<string, string> = { ...headers };
  if (body !== undefined) h['Content-Type'] = 'application/json';
  if (session) h.Authorization = `Bearer ${session.token}`;
  const res = await fetcher(`/api${path}`, { method, headers: h, body: body === undefined ? undefined : JSON.stringify(body) });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    if (res.status === 401 && session) {
      auth.set(null);
      onUnauthorized(); // AC-WEB-03
    }
    throw new ApiError(res.status, errorMessage(data?.detail));
  }
  return data as T;
}

async function rawRequest(method: string, path: string, body?: BodyInit): Promise<Response> {
  const h: Record<string, string> = {};
  if (session) h.Authorization = `Bearer ${session.token}`;
  const res = await fetcher(`/api${path}`, { method, headers: h, body });
  if (!res.ok) {
    const text = await res.text();
    const data = text ? JSON.parse(text) : null;
    if (res.status === 401 && session) {
      auth.set(null);
      onUnauthorized();
    }
    throw new ApiError(res.status, errorMessage(data?.detail));
  }
  return res;
}

export const api = {
  get: <T>(path: string) => request<T>('GET', path),
  post: <T>(path: string, body?: unknown, headers?: Record<string, string>) => request<T>('POST', path, body ?? {}, headers),
  put: <T>(path: string, body: unknown) => request<T>('PUT', path, body),
  /** multipart upload: the browser sets the boundary header itself */
  upload: async <T>(path: string, form: FormData): Promise<T> => (await rawRequest('POST', path, form)).json() as Promise<T>,
  /** authenticated preview: an object URL the caller must revoke */
  blobUrl: async (path: string): Promise<string> => URL.createObjectURL(await (await rawRequest('GET', path)).blob()),
  /** authenticated download: fetch the bytes, then hand them to the browser as a file */
  download: async (path: string, filename: string): Promise<void> => {
    const blob = await (await rawRequest('GET', path)).blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },
};
