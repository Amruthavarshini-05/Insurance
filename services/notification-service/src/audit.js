import { randomUUID } from 'node:crypto';

const SENSITIVE = new Set(['email', 'recipient_email', 'password', 'token', 'authorization']);

export function redact(value) {
  if (Array.isArray(value)) return value.map(redact);
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, SENSITIVE.has(k) ? '***' : redact(v)]));
  }
  return value;
}

export function audit(action, fields = {}) {
  const { actor = null, role = null, resource = null, outcome = 'SUCCESS', requestId = null, ...details } = fields;
  console.log(JSON.stringify({
    ts: new Date().toISOString(), type: 'audit', service: 'notification-service', action, actor, role, resource,
    outcome, request_id: requestId, details: redact(details),
  }));
}

export function auditMiddleware(req, res, next) {
  const requestId = req.headers['x-request-id'] ?? randomUUID().replaceAll('-', '');
  req.requestId = requestId;
  res.setHeader('x-request-id', requestId);
  const start = process.hrtime.bigint();
  res.on('finish', () => {
    if (req.path === '/health') return;
    audit('http.request', {
      actor: req.principal?.sub ?? null, role: req.principal?.role ?? null, resource: `${req.method} ${req.path}`,
      outcome: res.statusCode < 400 ? 'SUCCESS' : 'FAILURE', requestId, status: res.statusCode,
      duration_ms: Number(process.hrtime.bigint() - start) / 1e6,
    });
  });
  next();
}
