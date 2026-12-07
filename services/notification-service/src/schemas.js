import { z } from 'zod';

export const SendRequest = z
  .object({
    audience: z.enum(['ALL_CUSTOMERS', 'USER']),
    recipient_user_id: z.string().max(64).nullish(),
    subject: z.string().min(3).max(150),
    body: z.string().min(3).max(5000),
    channels: z.array(z.enum(['IN_APP', 'EMAIL'])).min(1),
    sent_by: z.string().max(64).nullish(),
  })
  .strict()
  .refine((v) => v.audience !== 'USER' || Boolean(v.recipient_user_id), {
    message: 'recipient_user_id is required when audience is USER',
    path: ['recipient_user_id'],
  });

/** Output guard: only these fields ever leave the service (no email addresses). */
export function publicNotification(n) {
  return {
    id: n.id,
    batch_id: n.batch_id,
    recipient_user_id: n.recipient_user_id,
    subject: n.subject,
    body: n.body,
    source: n.source,
    event_type: n.event_type ?? null,
    in_app: n.in_app,
    email_status: n.email_status,
    created_at: new Date(n.created_at).toISOString(),
    read_at: n.read_at ? new Date(n.read_at).toISOString() : null,
  };
}
