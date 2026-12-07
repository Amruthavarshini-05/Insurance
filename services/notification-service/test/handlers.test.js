import assert from 'node:assert/strict';
import { test } from 'node:test';
import { POLICY, event } from './helpers.js';
import { handleEvent } from '../src/handlers.js';
import { memoryMailer } from '../src/mailer.js';
import { memoryRepository } from '../src/repository/memory.js';
import { inr } from '../src/templates.js';

function deps(opts) {
  return { repo: memoryRepository(), mailer: memoryMailer(opts) };
}

test('AC-NOT-01 welcome on customer registration, none for staff', async () => {
  const d = deps();
  await handleEvent(d, event('user.registered', { user_id: 'u1', email: 'a@example.com', full_name: 'Asha', role: 'CUSTOMER' }));
  await handleEvent(d, event('user.registered', { user_id: 'u2', email: 'b@example.com', full_name: 'Uma', role: 'UNDERWRITER' }));
  const [n] = await d.repo.listForUser('u1');
  assert.equal(n.subject, 'Welcome to Acme Insurance');
  assert.equal(n.email_status, 'SENT');
  assert.equal((await d.repo.listForUser('u2')).length, 0);
  assert.equal((await d.repo.listCustomerRecipients()).length, 1);
});

test('AC-NOT-02 lifecycle events produce one notification each, idempotently', async () => {
  const d = deps();
  const cases = [
    ['policy.submitted', 'Application POL-2026-1A2B3C4D received'],
    ['policy.approved', 'Application POL-2026-1A2B3C4D approved – payment due'],
    ['policy.rejected', 'Update on application POL-2026-1A2B3C4D'],
    ['policy.activated', 'Policy POL-2026-1A2B3C4D is now active'],
  ];
  for (const [type, subject] of cases) {
    const e = event(type, POLICY);
    await handleEvent(d, e);
    await handleEvent(d, e); // duplicate delivery
    const subjects = (await d.repo.listForUser('user-1')).map((n) => n.subject);
    assert.ok(subjects.includes(subject), `${type} -> ${subject}`);
  }
  await handleEvent(d, event('payment.succeeded', { ...POLICY, amount: '9000.00', provider_ref: 'psp_1' }));
  await handleEvent(d, event('quote.created', { ...POLICY, sum_insured: '500000.00', total_premium: '9000.00',
    valid_until: '2026-12-31T00:00:00+00:00' }));
  const all = await d.repo.listForUser('user-1');
  assert.equal(all.length, 6);
  assert.ok(all.some((n) => n.body.includes('₹9,000.00')));
});

test('AC-NOT-05 mail failure still stores in-app notification', async () => {
  const d = deps({ fail: true });
  await handleEvent(d, event('policy.approved', POLICY));
  const [n] = await d.repo.listForUser('user-1');
  assert.equal(n.email_status, 'FAILED');
  assert.equal(n.in_app, true);
});

test('inr formats Indian grouping', () => {
  assert.equal(inr('1000000'), '₹10,00,000.00');
});

test('claim events notify the customer with what to do next', async () => {
  const d = deps();
  const claim = { claim_id: 'c1', claim_number: 'CLM-2026-0A1B2C3D', policy_number: 'POL-2026-1A2B3C4D',
    claim_type_label: 'Hospitalisation (reimbursement)', customer_user_id: 'user-1', customer_email: 'asha@example.com',
    customer_name: 'Asha', claimed_amount: '40000.00', approved_amount: null, reason: null, message: null };
  await handleEvent(d, event('claim.submitted', claim));
  await handleEvent(d, event('claim.action_required', { ...claim, message: 'Final hospital bill: missing' }));
  await handleEvent(d, event('claim.ready_for_review', claim));
  await handleEvent(d, event('claim.approved', { ...claim, approved_amount: '38000.00' }));
  const list = await d.repo.listForUser('user-1');
  const subjects = list.map((n) => n.subject);
  assert.equal(list.length, 3);  // ready_for_review is for staff, not the customer
  assert.ok(subjects.includes('Claim CLM-2026-0A1B2C3D received'));
  assert.ok(list.some((n) => n.body.includes('Final hospital bill: missing')));
  assert.ok(list.some((n) => n.body.includes(inr('38000.00'))));
});

test('KYC events notify the customer', async () => {
  const d = deps();
  const base = { customer_id: 'c1', user_id: 'user-9', customer_user_id: 'user-9', customer_email: 'asha@example.com',
    customer_name: 'Asha', kyc_status: 'REJECTED', message: 'Name on the document (Kiran Rao) does not match' };
  await handleEvent(d, event('kyc.rejected', base));
  await handleEvent(d, event('kyc.verified', { ...base, kyc_status: 'VERIFIED', message: null }));
  const list = await d.repo.listForUser('user-9');
  assert.equal(list.length, 2);
  assert.ok(list.some((n) => n.subject === 'KYC complete'));
  assert.ok(list.some((n) => n.body.includes('Kiran Rao')));
});
