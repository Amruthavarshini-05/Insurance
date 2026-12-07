import jwt from 'jsonwebtoken';
import { jwtSecret } from './config.js';

const ROLES = new Set(['CUSTOMER', 'ADMIN', 'UNDERWRITER', 'SERVICE']);

export function authenticate(req, res, next) {
  const header = req.headers.authorization ?? '';
  const [scheme, token] = header.split(' ');
  if (scheme?.toLowerCase() !== 'bearer' || !token) {
    return res.status(401).json({ detail: 'Missing bearer token' });
  }
  try {
    const claims = jwt.verify(token, jwtSecret(), { algorithms: ['HS256'], issuer: 'insurance-auth' });
    if (!claims.sub || !ROLES.has(claims.role)) throw new Error('bad claims');
    req.principal = { sub: claims.sub, role: claims.role };
    return next();
  } catch {
    return res.status(401).json({ detail: 'Invalid or expired token' });
  }
}

export const requireRoles = (...roles) => (req, res, next) =>
  roles.includes(req.principal?.role) ? next() : res.status(403).json({ detail: 'Insufficient role' });
