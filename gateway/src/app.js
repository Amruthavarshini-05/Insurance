import { randomUUID } from 'node:crypto';
import cors from 'cors';
import express from 'express';
import rateLimit from 'express-rate-limit';
import helmet from 'helmet';
import { createProxyMiddleware } from 'http-proxy-middleware';
import jwt from 'jsonwebtoken';
import { buildRoutes, isPublic, resolve } from './routes.js';

const ROLES = new Set(['CUSTOMER', 'ADMIN', 'UNDERWRITER', 'SERVICE']);
const MAX_BODY_BYTES = 1024 * 1024;

export function jwtSecret() {
  const secret = process.env.JWT_SECRET ?? '';
  if (secret.length < 32) throw new Error('JWT_SECRET must be set and at least 32 characters');
  return secret;
}

function log(record) {
  console.log(JSON.stringify({ ts: new Date().toISOString(), service: 'api-gateway', ...record }));
}

export function createApp(env = process.env) {
  const secret = jwtSecret();
  const routes = buildRoutes(env);
  const app = express();
  app.disable('x-powered-by');
  app.set('trust proxy', 1);

  app.use(helmet());
  const origins = (env.CORS_ORIGINS ?? 'http://localhost:3000,http://localhost:5173').split(',').map((s) => s.trim());
  app.use(cors({ origin: origins, allowedHeaders: ['Authorization', 'Content-Type', 'Idempotency-Key', 'x-request-id'],
    exposedHeaders: ['x-request-id'] }));

  // request id + access log
  app.use((req, res, next) => {
    req.requestId = req.headers['x-request-id'] ?? randomUUID().replaceAll('-', '');
    req.headers['x-request-id'] = req.requestId;
    res.setHeader('x-request-id', req.requestId);
    const start = Date.now();
    res.on('finish', () => log({ type: 'access', method: req.method, path: req.path, status: res.statusCode,
      actor: req.principal?.sub ?? null, role: req.principal?.role ?? null, request_id: req.requestId,
      duration_ms: Date.now() - start }));
    next();
  });

  app.get('/health', (_req, res) => res.json({ status: 'ok', service: 'api-gateway' }));

  const limiter = (limit) => rateLimit({ windowMs: 60_000, limit, standardHeaders: 'draft-7', legacyHeaders: false,
    handler: (_req, res) => res.status(429).json({ detail: 'Too many requests' }) });
  app.use('/api/auth', limiter(Number(env.AUTH_RATE_LIMIT_PER_MIN ?? 20)));
  app.use('/api/assistant/ask', limiter(Number(env.ASSISTANT_RATE_LIMIT_PER_MIN ?? 30)));  // LLM calls cost money
  // File uploads: policy wordings and claim documents (10 MB file + multipart overhead)
  const UPLOAD = /^\/api\/(documents\/upload|claims\/[^/]+\/documents|customers\/me\/kyc\/documents)\/?$/;
  const MAX_BODY = (path) => (UPLOAD.test(path) ? 11 * 1024 * 1024 : MAX_BODY_BYTES);
  app.use('/api', limiter(Number(env.RATE_LIMIT_PER_MIN ?? 300)));

  // edge guards
  app.use('/api', (req, res, next) => {
    const path = req.originalUrl.split('?')[0];
    if (/\/internal(\/|$)/i.test(path)) return res.status(404).json({ detail: 'Not found' });
    if (Number(req.headers['content-length'] ?? 0) > MAX_BODY(path)) {
      return res.status(413).json({ detail: 'Request body too large' });
    }
    req.route_ = resolve(routes, path);
    if (!req.route_) return res.status(404).json({ detail: 'Not found' });
    if (isPublic(req.method, path) || req.method === 'OPTIONS') return next();
    const [scheme, token] = (req.headers.authorization ?? '').split(' ');
    if (scheme?.toLowerCase() !== 'bearer' || !token) return res.status(401).json({ detail: 'Missing bearer token' });
    try {
      const claims = jwt.verify(token, secret, { algorithms: ['HS256'], issuer: 'insurance-auth' });
      if (!claims.sub || !ROLES.has(claims.role)) throw new Error('bad claims');
      req.principal = { sub: claims.sub, role: claims.role };
      return next();
    } catch {
      return res.status(401).json({ detail: 'Invalid or expired token' });
    }
  });

  app.use(createProxyMiddleware({
    pathFilter: '/api',
    router: (req) => req.route_.target,
    target: routes[0].target,
    changeOrigin: true,
    xfwd: true,
    pathRewrite: (path) => path.replace(/^\/api/, ''),
    // LLM-backed calls (assistant answers, claim document checks with OCR) can take a while
    proxyTimeout: Number(env.PROXY_TIMEOUT_MS ?? 120_000),
    on: {
      error: (_err, _req, res) => {
        if (!res.headersSent) {
          res.writeHead(502, { 'Content-Type': 'application/json' });
        }
        res.end(JSON.stringify({ detail: 'Upstream service unavailable' }));
      },
    },
  }));

  app.use((_req, res) => res.status(404).json({ detail: 'Not found' }));
  return app;
}
