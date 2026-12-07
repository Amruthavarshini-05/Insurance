import { randomUUID } from 'node:crypto';
import jwt from 'jsonwebtoken';

process.env.JWT_SECRET = 'test-only-secret-not-for-production-0123456789';

export function token(role = 'CUSTOMER', sub = 'user-1') {
  return `Bearer ${jwt.sign({ sub, role }, process.env.JWT_SECRET, { issuer: 'insurance-auth', expiresIn: 600 })}`;
}

export function event(type, data) {
  return { event_id: randomUUID(), type, version: 1, occurred_at: new Date().toISOString(), producer: 'test', data };
}

export const POLICY = {
  policy_id: 'pol-1', policy_number: 'POL-2026-1A2B3C4D', customer_user_id: 'user-1', customer_email: 'asha@example.com',
  customer_name: 'Asha Test', product_code: 'HEALTH', annual_premium: '9000.00', reason: null,
  start_date: '2026-12-01', end_date: '2027-11-30',
};
