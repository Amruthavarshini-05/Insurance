/** Event → notification templates. Only fields from docs/04-events.md are used. */

const PRODUCT_NAMES = {
  TERM_LIFE: 'Term Life Protect',
  HEALTH: 'Health Shield (Individual)',
  MOTOR: 'Motor Secure (Private Car, Comprehensive)',
};

export function inr(value) {
  const n = Number(value);
  return `₹${n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

const product = (d) => PRODUCT_NAMES[d.product_code] ?? d.product_code;
const hello = (d) => `Dear ${d.customer_name ?? 'customer'},`;

export const TEMPLATES = {
  'user.registered': (d) =>
    d.role !== 'CUSTOMER'
      ? null
      : {
          subject: 'Welcome to Acme Insurance',
          body: `Dear ${d.full_name}, your account is ready. Complete your profile to get your first quote.`,
        },
  'quote.created': (d) => ({
    subject: `Your ${product(d)} quote is ready`,
    body: `${hello(d)} your quote for a sum insured of ${inr(d.sum_insured)} has an annual premium of ${inr(d.total_premium)}. It is valid until ${String(d.valid_until).slice(0, 10)}.`,
  }),
  'policy.submitted': (d) => ({
    subject: `Application ${d.policy_number} received`,
    body: `${hello(d)} we have received your application for ${product(d)}. An underwriter will review it shortly.`,
  }),
  'policy.approved': (d) => ({
    subject: `Application ${d.policy_number} approved – payment due`,
    body: `${hello(d)} your application has been approved. Pay the first annual premium of ${inr(d.annual_premium)} to start your cover.`,
  }),
  'policy.rejected': (d) => ({
    subject: `Update on application ${d.policy_number}`,
    body: `${hello(d)} we are unable to offer cover on this application. Reason: ${d.reason ?? 'not specified'}. No premium has been charged.`,
  }),
  'payment.succeeded': (d) => ({
    subject: `Payment received for ${d.policy_number}`,
    body: `${hello(d)} we received ${inr(d.amount)} (reference ${d.provider_ref}). Your policy schedule will follow.`,
  }),
  'payment.failed': (d) => ({
    subject: `Payment failed for ${d.policy_number}`,
    body: `${hello(d)} your payment of ${inr(d.amount)} did not go through (${d.failure_reason ?? 'declined'}). Please try again from My Policies.`,
  }),
  'claim.submitted': (d) => ({
    subject: `Claim ${d.claim_number} received`,
    body: `${hello(d)} we have received your ${String(d.claim_type_label ?? 'insurance').toLowerCase()} claim for ${inr(d.claimed_amount)} on policy ${d.policy_number}. We are checking your documents now.`,
  }),
  'claim.action_required': (d) => ({
    subject: `Action needed on claim ${d.claim_number}`,
    body: `${hello(d)} we need something from you before we can continue with claim ${d.claim_number}: ${d.message ?? 'please check your documents'}. Open Claims to upload the documents and submit again.`,
  }),
  'claim.approved': (d) => ({
    subject: `Claim ${d.claim_number} approved`,
    body: `${hello(d)} your claim ${d.claim_number} has been approved for ${inr(d.approved_amount)}. Your claim decision letter is in My Documents.`,
  }),
  'claim.rejected': (d) => ({
    subject: `Update on claim ${d.claim_number}`,
    body: `${hello(d)} we are unable to pay claim ${d.claim_number}. Reason: ${d.reason ?? 'not specified'}. Your claim decision letter is in My Documents.`,
  }),
  'kyc.verified': (d) => ({
    subject: 'KYC complete',
    body: `${hello(d)} your KYC documents are verified. You can now apply for policies.`,
  }),
  'kyc.rejected': (d) => ({
    subject: 'KYC document not accepted',
    body: `${hello(d)} one of your KYC documents could not be verified: ${d.message ?? 'see your profile'}. Please upload it again from your profile.`,
  }),
  'kyc.needs_review': (d) => ({
    subject: 'KYC document received',
    body: `${hello(d)} we received your ${String(d.doc_type ?? 'KYC').replaceAll('_', ' ').toLowerCase()} document. Our team is checking it and will update you soon.`,
  }),
  'policy.activated': (d) => ({
    subject: `Policy ${d.policy_number} is now active`,
    body: `${hello(d)} your ${product(d)} policy is active from ${d.start_date} to ${d.end_date}. Your policy schedule is in My Documents.`,
  }),
};

export const SUBSCRIBED_EVENTS = Object.keys(TEMPLATES);
