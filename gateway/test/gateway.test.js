import assert from 'node:assert/strict';
import http from 'node:http';
import { after, before, test } from 'node:test';
import jwt from 'jsonwebtoken';
import request from 'supertest';

process.env.JWT_SECRET = 'test-only-secret-not-for-production-0123456789';
const { createApp } = await import('../src/app.js');

let upstream;
let upstreamUrl;
const seen = [];

before(async () => {
  upstream = http.createServer((req, res) => {
    seen.push({ method: req.method, url: req.url, auth: req.headers.authorization, rid: req.headers['x-request-id'] });
    req.resume(); // read the whole body before answering, like a real service
    req.on('end', () => {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ upstream: true, url: req.url }));
    });
  });
  await new Promise((r) => upstream.listen(0, r));
  upstreamUrl = `http://127.0.0.1:${upstream.address().port}`;
});
after(() => upstream.close());

function app(extra = {}) {
  const env = { ...process.env, AUTH_RATE_LIMIT_PER_MIN: '1000', ...extra };
  for (const name of ['AUTH', 'CUSTOMER', 'POLICY', 'PREMIUM', 'PAYMENT', 'NOTIFICATION', 'DOCUMENT', 'ADMIN', 'ASSISTANT', 'CLAIMS']) {
    env[`${name}_SERVICE_URL`] = extra[`${name}_SERVICE_URL`] ?? upstreamUrl;
  }
  return createApp(env);
}
const token = (role = 'CUSTOMER') =>
  `Bearer ${jwt.sign({ sub: 'user-1', role }, process.env.JWT_SECRET, { issuer: 'insurance-auth', expiresIn: 60 })}`;

test('AC-GW-01 public routes need no token', async () => {
  const a = app();
  const r = await request(a).get('/api/premium/products').expect(200);
  assert.equal(r.body.url, '/premium/products');
  await request(a).post('/api/auth/login').send({}).expect(200);
});

test('AC-GW-02 protected routes require a valid JWT and are rewritten', async () => {
  const a = app();
  await request(a).get('/api/policies').expect(401);
  await request(a).get('/api/policies').set('Authorization', 'Bearer junk').expect(401);
  const forged = jwt.sign({ sub: 'x', role: 'ADMIN' }, 'another-secret-another-secret-another-secret', { issuer: 'insurance-auth' });
  await request(a).get('/api/policies').set('Authorization', `Bearer ${forged}`).expect(401);
  const r = await request(a).get('/api/policies?status=APPROVED').set('Authorization', token()).expect(200);
  assert.equal(r.body.url, '/policies?status=APPROVED');
  assert.ok(seen.at(-1).auth.startsWith('Bearer '));
});

test('AC-GW-03 internal paths are blocked', async () => {
  const a = app();
  await request(a).get('/api/customers/internal/x').set('Authorization', token('ADMIN')).expect(404);
  await request(a).post('/api/policies/internal/1/decision').set('Authorization', token('ADMIN')).expect(404);
  assert.ok(!seen.some((s) => s.url.includes('internal')));
});

test('AC-GW-04 unknown prefix is 404', async () => {
  await request(app()).get('/api/unknown').set('Authorization', token()).expect(404);
  await request(app()).get('/elsewhere').expect(404);
});

test('AC-GW-05 request id is returned and forwarded', async () => {
  const r = await request(app()).get('/api/quotes').set('Authorization', token()).set('x-request-id', 'abc123').expect(200);
  assert.equal(r.headers['x-request-id'], 'abc123');
  assert.equal(seen.at(-1).rid, 'abc123');
});

test('AC-GW-06 auth rate limit', async () => {
  const a = app({ AUTH_RATE_LIMIT_PER_MIN: '2' });
  await request(a).post('/api/auth/login').send({}).expect(200);
  await request(a).post('/api/auth/login').send({}).expect(200);
  await request(a).post('/api/auth/login').send({}).expect(429);
});

test('AC-GW-07 upstream down gives 502', async () => {
  const a = app({ POLICY_SERVICE_URL: 'http://127.0.0.1:1' });
  await request(a).get('/api/policies').set('Authorization', token()).expect(502);
});

test('oversized body is rejected', async () => {
  await request(app()).post('/api/quotes').set('Authorization', token()).set('Content-Type', 'text/plain')
    .send('x'.repeat(1024 * 1024 + 10)).expect(413);
});

test('assistant route is protected, forwarded and rate limited', async () => {
  const a = app({ ASSISTANT_RATE_LIMIT_PER_MIN: '3' });  // the 401 attempt counts too
  await request(a).post('/api/assistant/ask').send({}).expect(401);
  const r = await request(a).post('/api/assistant/ask').set('Authorization', token()).send({}).expect(200);
  assert.equal(r.body.url, '/assistant/ask');
  await request(a).post('/api/assistant/ask').set('Authorization', token()).send({}).expect(200);
  await request(a).post('/api/assistant/ask').set('Authorization', token()).send({}).expect(429);
});

test('document uploads may be up to 11 MB, other bodies 1 MB', async () => {
  await request(app()).post('/api/documents/upload').set('Authorization', token('ADMIN')).set('Content-Type', 'text/plain')
    .send('x'.repeat(2 * 1024 * 1024)).expect(200);
});

test('claims route is protected and forwarded; claim document uploads may be 11 MB', async () => {
  await request(app()).get('/api/claims').expect(401);
  const r = await request(app()).get('/api/claims?status=PENDING_APPROVAL').set('Authorization', token('ADMIN')).expect(200);
  assert.equal(r.body.url, '/claims?status=PENDING_APPROVAL');
  await request(app()).post('/api/claims/abc123/documents').set('Authorization', token()).set('Content-Type', 'text/plain')
    .send('x'.repeat(2 * 1024 * 1024)).expect(200);
  await request(app()).post('/api/claims/abc123/submit').set('Authorization', token()).set('Content-Type', 'text/plain')
    .send('x'.repeat(2 * 1024 * 1024)).expect(413);
});

test('KYC routes go to customer-service; KYC uploads may be 11 MB', async () => {
  const r = await request(app()).get('/api/kyc?needs_review=true').set('Authorization', token('ADMIN')).expect(200);
  assert.equal(r.body.url, '/kyc?needs_review=true');
  await request(app()).post('/api/customers/me/kyc/documents').set('Authorization', token()).set('Content-Type', 'text/plain')
    .send('x'.repeat(2 * 1024 * 1024)).expect(200);
});
