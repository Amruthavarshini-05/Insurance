/** Routing table — must match specs/api-gateway/routing.md */
export function buildRoutes(env = process.env) {
  const url = (name, port) => env[name] ?? `http://localhost:${port}`;
  return [
    { prefix: '/api/auth', target: url('AUTH_SERVICE_URL', 8001) },
    { prefix: '/api/customers', target: url('CUSTOMER_SERVICE_URL', 8002) },
    { prefix: '/api/kyc', target: url('CUSTOMER_SERVICE_URL', 8002) },
    { prefix: '/api/quotes', target: url('POLICY_SERVICE_URL', 8003) },
    { prefix: '/api/policies', target: url('POLICY_SERVICE_URL', 8003) },
    { prefix: '/api/premium', target: url('PREMIUM_SERVICE_URL', 8004) },
    { prefix: '/api/payments', target: url('PAYMENT_SERVICE_URL', 8005) },
    { prefix: '/api/notifications', target: url('NOTIFICATION_SERVICE_URL', 8006) },
    { prefix: '/api/documents', target: url('DOCUMENT_SERVICE_URL', 8007) },
    { prefix: '/api/rag', target: url('DOCUMENT_SERVICE_URL', 8007) },
    { prefix: '/api/admin', target: url('ADMIN_SERVICE_URL', 8008) },
    { prefix: '/api/assistant', target: url('ASSISTANT_SERVICE_URL', 8009) },
    { prefix: '/api/claims', target: url('CLAIMS_SERVICE_URL', 8010) },
  ];
}

/** Explicit allow-list of routes that do not need a JWT. */
export const PUBLIC_ROUTES = [
  ['POST', '/api/auth/register'],
  ['POST', '/api/auth/login'],
  ['GET', '/api/premium/products'],
];

export function resolve(routes, path) {
  return routes.find((r) => path === r.prefix || path.startsWith(`${r.prefix}/`)) ?? null;
}

export function isPublic(method, path) {
  const clean = path.replace(/\/+$/, '');
  return PUBLIC_ROUTES.some(([m, p]) => m === method && p === clean);
}
