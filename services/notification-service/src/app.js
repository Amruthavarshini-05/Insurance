import express from 'express';
import { audit, auditMiddleware } from './audit.js';
import { authenticate, requireRoles } from './auth.js';
import { deliver } from './handlers.js';
import { SendRequest, publicNotification } from './schemas.js';

/** Single source of truth for exposed operations (checked against the OpenAPI spec). */
export const ROUTES = [
  ['get', '/notifications/me'],
  ['post', '/notifications/{notification_id}/read'],
  ['post', '/notifications'],
  ['get', '/notifications'],
];

const asyncRoute = (fn) => (req, res, next) => Promise.resolve(fn(req, res, next)).catch(next);

export function createApp({ repo, mailer }) {
  const app = express();
  app.disable('x-powered-by');
  app.use(express.json({ limit: '100kb' }));
  app.use(auditMiddleware);

  app.get('/health', (_req, res) => res.json({ status: 'ok', service: 'notification-service' }));

  app.use('/notifications', authenticate);

  app.get('/notifications/me', asyncRoute(async (req, res) => {
    const rows = await repo.listForUser(req.principal.sub);
    res.json(rows.map(publicNotification));
  }));

  app.post('/notifications/:notificationId/read', asyncRoute(async (req, res) => {
    const n = await repo.markRead(req.params.notificationId, req.principal.sub);
    if (!n) return res.status(404).json({ detail: 'Notification not found' });
    return res.json(publicNotification(n));
  }));

  app.post('/notifications', requireRoles('ADMIN', 'SERVICE'), asyncRoute(async (req, res) => {
    const parsed = SendRequest.safeParse(req.body);
    if (!parsed.success) return res.status(422).json({ detail: parsed.error.issues });
    const body = parsed.data;
    let recipients;
    if (body.audience === 'ALL_CUSTOMERS') {
      recipients = await repo.listCustomerRecipients();
    } else {
      const known = await repo.getRecipient(body.recipient_user_id);
      recipients = [known ?? { user_id: body.recipient_user_id, email: null }];
    }
    const channels = [...new Set(body.channels)];
    const { batchId, created } = await deliver({ repo, mailer }, {
      recipients, subject: body.subject, body: body.body, channels, source: 'ADMIN',
    });
    audit('notification.send', {
      actor: body.sent_by ?? req.principal.sub, role: req.principal.role, resource: `batch:${batchId}`,
      requestId: req.requestId, audience: body.audience, delivered: created.length,
    });
    return res.status(201).json({
      id: batchId, audience: body.audience, recipient_user_id: body.recipient_user_id ?? null, channels,
      subject: body.subject, delivered_count: created.length, created_at: new Date().toISOString(),
    });
  }));

  app.get('/notifications', requireRoles('ADMIN'), asyncRoute(async (_req, res) => {
    const rows = await repo.listAll();
    res.json(rows.map(publicNotification));
  }));

  app.use((_req, res) => res.status(404).json({ detail: 'Not found' }));
  // Output guard: never leak stack traces
  app.use((err, req, res, _next) => {
    if (err.type === 'entity.parse.failed') return res.status(422).json({ detail: 'Invalid JSON body' });
    audit('unhandled_error', { resource: `${req.method} ${req.path}`, outcome: 'FAILURE', error: err.message });
    return res.status(500).json({ detail: 'Internal server error' });
  });
  return app;
}
