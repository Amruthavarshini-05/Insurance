import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import request from 'supertest';
import { POLICY, event, token } from './helpers.js';
import { createApp } from '../src/app.js';
import { handleEvent } from '../src/handlers.js';
import { memoryMailer } from '../src/mailer.js';
import { memoryRepository } from '../src/repository/memory.js';

let deps;
let app;

beforeEach(async () => {
  deps = { repo: memoryRepository(), mailer: memoryMailer() };
  app = createApp(deps);
  for (const [id, role] of [['user-1', 'CUSTOMER'], ['user-2', 'CUSTOMER'], ['admin-1', 'ADMIN']]) {
    await handleEvent(deps, event('user.registered', { user_id: id, email: `${id}@example.com`, full_name: id, role }));
  }
});

test('auth required', async () => {
  await request(app).get('/notifications/me').expect(401);
  await request(app).get('/notifications/me').set('Authorization', 'Bearer nope').expect(401);
});

test('AC-NOT-03 own notifications only, mark read', async () => {
  await handleEvent(deps, event('policy.approved', POLICY));
  const mine = await request(app).get('/notifications/me').set('Authorization', token('CUSTOMER', 'user-1')).expect(200);
  assert.equal(mine.body.length, 2); // welcome + approval
  const other = await request(app).get('/notifications/me').set('Authorization', token('CUSTOMER', 'user-2')).expect(200);
  assert.equal(other.body.length, 1);
  const id = mine.body[0].id;
  await request(app).post(`/notifications/${id}/read`).set('Authorization', token('CUSTOMER', 'user-2')).expect(404);
  const read = await request(app).post(`/notifications/${id}/read`).set('Authorization', token('CUSTOMER', 'user-1')).expect(200);
  assert.ok(read.body.read_at);
});

test('AC-NOT-04 broadcast and direct send', async () => {
  const body = { audience: 'ALL_CUSTOMERS', subject: 'Diwali offer', body: 'Renew early and save.', channels: ['IN_APP', 'EMAIL'] };
  const r = await request(app).post('/notifications').set('Authorization', token('ADMIN', 'admin-1')).send(body).expect(201);
  assert.equal(r.body.delivered_count, 2);
  const direct = await request(app).post('/notifications').set('Authorization', token('SERVICE', 'service:admin'))
    .send({ ...body, audience: 'USER', recipient_user_id: 'user-1', channels: ['IN_APP'] }).expect(201);
  assert.equal(direct.body.delivered_count, 1);
  await request(app).post('/notifications').set('Authorization', token('CUSTOMER')).send(body).expect(403);
  await request(app).post('/notifications').set('Authorization', token('ADMIN')).send({ ...body, audience: 'USER' }).expect(422);
  await request(app).post('/notifications').set('Authorization', token('ADMIN')).send({ ...body, extra: 1 }).expect(422);
});

test('AC-NOT-06 email addresses are never returned', async () => {
  await handleEvent(deps, event('policy.approved', POLICY));
  const all = await request(app).get('/notifications').set('Authorization', token('ADMIN', 'admin-1')).expect(200);
  assert.ok(!JSON.stringify(all.body).includes('@example.com'));
});

test('AC-NOT-07 list all is admin only', async () => {
  await request(app).get('/notifications').set('Authorization', token('CUSTOMER')).expect(403);
  await request(app).get('/notifications').set('Authorization', token('SERVICE')).expect(403);
});
