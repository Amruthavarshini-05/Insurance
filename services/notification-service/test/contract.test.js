import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import Ajv2020 from 'ajv/dist/2020.js';
import addFormats from 'ajv-formats';
import yaml from 'js-yaml';
import request from 'supertest';
import { POLICY, event, token } from './helpers.js';
import { ROUTES, createApp } from '../src/app.js';
import { handleEvent } from '../src/handlers.js';
import { memoryMailer } from '../src/mailer.js';
import { memoryRepository } from '../src/repository/memory.js';

const spec = yaml.load(readFileSync(new URL('../../../specs/notification-service/openapi.yaml', import.meta.url)));
const ajv = new Ajv2020({ strict: false });
addFormats(ajv);

function validate(method, path, status, body) {
  let response = spec.paths[path][method].responses[String(status)];
  if (response.$ref) response = response.$ref.replace('#/', '').split('/').reduce((node, key) => node[key], spec);
  const schema = response.content['application/json'].schema;
  const ok = ajv.validate({ ...schema, components: spec.components }, body);
  assert.ok(ok, `${method.toUpperCase()} ${path} ${status}: ${ajv.errorsText()}`);
}

test('routes match the OpenAPI spec', () => {
  const specOps = Object.entries(spec.paths).flatMap(([p, item]) => Object.keys(item).map((m) => `${m} ${p}`));
  const appOps = ROUTES.map(([m, p]) => `${m} ${p}`);
  assert.deepEqual(appOps.sort(), specOps.sort());
});

test('responses match the OpenAPI spec', async () => {
  const deps = { repo: memoryRepository(), mailer: memoryMailer() };
  const app = createApp(deps);
  await handleEvent(deps, event('user.registered', { user_id: 'user-1', email: 'a@example.com', full_name: 'A', role: 'CUSTOMER' }));
  await handleEvent(deps, event('policy.approved', POLICY));
  const me = await request(app).get('/notifications/me').set('Authorization', token()).expect(200);
  validate('get', '/notifications/me', 200, me.body);
  const read = await request(app).post(`/notifications/${me.body[0].id}/read`).set('Authorization', token()).expect(200);
  validate('post', '/notifications/{notification_id}/read', 200, read.body);
  const sent = await request(app).post('/notifications').set('Authorization', token('ADMIN', 'admin-1'))
    .send({ audience: 'ALL_CUSTOMERS', subject: 'Hello', body: 'World', channels: ['IN_APP'] }).expect(201);
  validate('post', '/notifications', 201, sent.body);
  const all = await request(app).get('/notifications').set('Authorization', token('ADMIN', 'admin-1')).expect(200);
  validate('get', '/notifications', 200, all.body);
  const bad = await request(app).post('/notifications').set('Authorization', token('ADMIN')).send({}).expect(422);
  validate('post', '/notifications', 422, bad.body);
});
