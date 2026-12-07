import { randomUUID } from 'node:crypto';
import { audit } from './audit.js';
import { TEMPLATES } from './templates.js';

const newId = () => randomUUID().replaceAll('-', '');

/** Create one notification per recipient and deliver it on the requested channels. */
export async function deliver({ repo, mailer }, { recipients, subject, body, channels, source, eventType = null,
  sourceEventId = null, batchId = newId() }) {
  const created = [];
  for (const r of recipients) {
    if (sourceEventId && (await repo.existsForEvent(sourceEventId, r.user_id))) continue; // idempotent
    const wantsEmail = channels.includes('EMAIL');
    const n = {
      id: newId(),
      batch_id: batchId,
      recipient_user_id: r.user_id,
      recipient_email: r.email ?? null,
      subject,
      body,
      source,
      event_type: eventType,
      source_event_id: sourceEventId,
      in_app: channels.includes('IN_APP'),
      email_status: !wantsEmail ? 'NOT_REQUESTED' : r.email ? 'PENDING' : 'SKIPPED',
      created_at: new Date().toISOString(),
      read_at: null,
    };
    if (n.email_status === 'PENDING') {
      try {
        await mailer.send({ to: r.email, subject, text: body });
        n.email_status = 'SENT';
      } catch (err) {
        n.email_status = 'FAILED'; // AC-NOT-05: in-app copy is still stored
        audit('notification.email', { resource: `notification:${n.id}`, outcome: 'FAILURE', error: err.message });
      }
    }
    await repo.insert(n);
    created.push(n);
  }
  return { batchId, created };
}

/** Domain event → customer notification (BR-N1). */
export async function handleEvent(deps, event) {
  const { repo } = deps;
  const d = event.data ?? {};
  if (event.type === 'user.registered') {
    await repo.upsertRecipient({ user_id: d.user_id, email: d.email, full_name: d.full_name, role: d.role });
  }
  const template = TEMPLATES[event.type];
  if (!template) return null;
  const message = template(d);
  if (!message) return null;
  const userId = d.customer_user_id ?? d.user_id;
  const known = await repo.getRecipient(userId);
  const recipient = { user_id: userId, email: d.customer_email ?? known?.email ?? d.email ?? null };
  const result = await deliver(deps, {
    recipients: [recipient], subject: message.subject, body: message.body, channels: ['IN_APP', 'EMAIL'],
    source: 'SYSTEM', eventType: event.type, sourceEventId: event.event_id,
  });
  audit('notification.event', { actor: 'system', resource: `user:${userId}`, event_type: event.type,
    created: result.created.length });
  return result;
}
