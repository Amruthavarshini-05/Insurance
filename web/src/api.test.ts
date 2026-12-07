import { describe, expect, it, vi } from 'vitest';
import { ApiError, api, auth, setFetcher } from './api';

function respond(status: number, body: unknown) {
  return vi.fn(async () => new Response(JSON.stringify(body), { status }));
}

describe('api client', () => {
  it('sends the bearer token and JSON body to /api', async () => {
    const f = respond(200, { ok: true });
    setFetcher(f as unknown as typeof fetch);
    auth.set({ token: 'abc', role: 'CUSTOMER', userId: 'u1', email: 'a@example.com' });
    await api.post('/quotes', { product_code: 'HEALTH' });
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('/api/quotes');
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer abc');
    expect(init.body).toBe('{"product_code":"HEALTH"}');
  });

  it('throws ApiError with the service detail', async () => {
    setFetcher(respond(409, { detail: 'Quote is EXPIRED (BR-P1)' }) as unknown as typeof fetch);
    await expect(api.post('/policies', {})).rejects.toEqual(new ApiError(409, 'Quote is EXPIRED (BR-P1)'));
  });

  it('signs out on 401 (AC-WEB-03)', async () => {
    const signedOut = vi.fn();
    auth.onUnauthorized(signedOut);
    auth.set({ token: 'expired', role: 'CUSTOMER', userId: 'u1', email: 'a@example.com' });
    setFetcher(respond(401, { detail: 'Invalid or expired token' }) as unknown as typeof fetch);
    await expect(api.get('/policies')).rejects.toBeInstanceOf(ApiError);
    expect(auth.get()).toBeNull();
    expect(signedOut).toHaveBeenCalled();
  });
});
