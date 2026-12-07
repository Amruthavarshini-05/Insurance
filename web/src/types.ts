// Mirrors the OpenAPI schemas in specs/*/openapi.yaml
export type ProductCode = 'TERM_LIFE' | 'HEALTH' | 'MOTOR';

export interface Product {
  product_code: ProductCode;
  name: string;
  min_sum_insured: string;
  max_sum_insured: string;
  min_term_years: number;
  max_term_years: number;
  min_age: number;
  max_age: number;
}

export interface Customer {
  id: string;
  full_name: string;
  email: string;
  date_of_birth: string;
  age: number;
  phone: string;
  address_line: string;
  city: string;
  state: string;
  postal_code: string;
  occupation_class: 'LOW' | 'MEDIUM' | 'HIGH';
  smoker: boolean;
  kyc_status?: KycStatus;
}

export interface Breakdown {
  base_premium: string;
  age_factor: string;
  risk_multiplier: string;
  loaded_premium: string;
  min_premium_applied: boolean;
  net_premium: string;
  gst_rate: string;
  gst: string;
  total_premium: string;
}

export interface Quote {
  id: string;
  product_code: ProductCode;
  sum_insured: string;
  term_years: number;
  age_at_quote: number;
  breakdown: Breakdown;
  total_premium: string;
  rule_version: number;
  status: 'ACTIVE' | 'CONVERTED' | 'EXPIRED';
  valid_until: string;
  created_at: string;
}

export interface Policy {
  id: string;
  policy_number: string;
  customer_name: string;
  customer_user_id: string;
  product_code: ProductCode;
  sum_insured: string;
  term_years: number;
  annual_premium: string;
  status: 'PENDING_REVIEW' | 'APPROVED' | 'REJECTED' | 'ACTIVE';
  nominee_name: string;
  start_date: string | null;
  end_date: string | null;
  decision_reason: string | null;
  submitted_at: string;
}

export interface Payment {
  id: string;
  status: 'SUCCEEDED' | 'FAILED';
  amount: string;
  failure_reason: string | null;
}

export interface DocumentSummary {
  id: string;
  doc_type: string;
  title: string;
  visibility: 'PRIVATE' | 'PUBLIC';
  product_code: string;
  policy_number: string | null;
  version: number;
  source_file: string | null;
  size_bytes: number;
  created_at: string;
}

export interface DocumentFull extends DocumentSummary {
  content_markdown: string;
  metadata: Record<string, unknown>;
}

export interface SearchResult {
  chunk_id: string;
  document_id: string;
  title: string;
  section: string;
  text: string;
  score: number;
}

export interface Notification {
  id: string;
  subject: string;
  body: string;
  source: 'SYSTEM' | 'ADMIN';
  created_at: string;
  read_at: string | null;
}

export interface PremiumRule {
  product_code: ProductCode;
  name: string;
  version: number;
  updated_by: string;
  updated_at: string;
  [key: string]: unknown;
}

export interface Summary {
  users_registered: number;
  quotes_created: number;
  policies_submitted: number;
  policies_approved: number;
  policies_rejected: number;
  policies_active: number;
  payments_succeeded: number;
  payments_failed: number;
  premium_collected: string;
  approval_rate: number | null;
  claims?: { submitted: number; awaiting_officer: number; awaiting_customer: number; approved: number; rejected: number; amount_approved: string };
  by_product: Record<string, { quotes: number; policies_submitted: number; policies_active: number; premium_collected: string }>;
}

export interface EventRecord {
  event_id: string;
  type: string;
  producer: string;
  occurred_at: string;
}

export interface Citation {
  n: number;
  document_id: string;
  chunk_id: string;
  title: string;
  section: string;
  doc_type: string;
}

export interface AskResponse {
  conversation_id: string;
  message_id: string;
  answer: string;
  citations: Citation[];
  grounded: boolean;
  model: string | null;
  latency_ms: number;
}

export interface ConversationSummary {
  id: string;
  title: string;
  message_count: number;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  citations: Citation[];
  grounded: boolean | null;
  created_at: string;
}

export interface Conversation extends ConversationSummary {
  messages: ChatMessage[];
}

export interface FeedbackReview {
  id: string;
  message_id: string;
  rating: 'UP' | 'DOWN';
  comment: string | null;
  created_at: string;
  user_id: string;
  question: string;
  answer: string;
  grounded: boolean | null;
  model: string | null;
}

// ---------- claims (specs/claims-service/openapi.yaml) ----------
export type ClaimStatus = 'DRAFT' | 'AI_REVIEW' | 'ACTION_REQUIRED' | 'PENDING_APPROVAL' | 'APPROVED' | 'REJECTED';
export type ClaimType = 'HOSPITALISATION' | 'ACCIDENT_DAMAGE' | 'THEFT' | 'DEATH';

export interface DocRequirement {
  doc_type: string;
  label: string;
  description: string;
  required: boolean;
}

export interface ClaimTypeRequirement {
  product_code: ProductCode;
  claim_type: ClaimType;
  label: string;
  documents: DocRequirement[];
}

export interface Check {
  name: string;
  result: 'PASS' | 'FAIL' | 'UNSURE';
  detail: string;
}

export interface ClaimDocument {
  id: string;
  doc_type: string;
  label: string;
  filename: string;
  size_bytes: number;
  uploaded_at: string;
  validation_status: 'VALID' | 'INVALID' | 'UNVERIFIED';
  validation_message: string;
  checks: Check[];
}

export interface ChecklistItem extends DocRequirement {
  document: ClaimDocument | null;
}

export interface ClaimSummary {
  id: string;
  claim_number: string;
  policy_number: string;
  product_code: ProductCode;
  claim_type: ClaimType;
  claimed_amount: string;
  status: ClaimStatus;
  customer_name: string;
  created_at: string;
  submitted_at: string | null;
}

export interface Claim extends ClaimSummary {
  policy_id: string;
  claim_type_label: string;
  incident_date: string;
  description: string;
  status_message: string;
  action_message: string | null;
  approved_amount: string | null;
  decision_reason: string | null;
  decided_at: string | null;
  sum_insured: string;
  available_cover: string;
  checklist: ChecklistItem[];
}

export interface RiskFlag {
  code: string;
  detail: string;
}

export interface AiAssessment {
  recommendation: 'APPROVE' | 'REVIEW_CAREFULLY';
  summary: string;
  risk_flags: RiskFlag[];
  suggested_amount: string;
  reviewed_at: string;
  model: string | null;
}

export interface ReviewDocument extends ClaimDocument {
  detected_type: string | null;
  extracted: Record<string, string | null>;
  ai_notes: string[];
  read_method: 'text' | 'pdf-text' | 'ocr' | 'none';
}

export interface HistoryEntry {
  from_status: string | null;
  to_status: string;
  actor: string;
  note: string | null;
  at: string;
}

export interface ClaimReview extends Claim {
  customer_user_id: string;
  approved_so_far: string;
  policy_start: string;
  policy_end: string;
  nominee_name: string;
  ai: AiAssessment | null;
  documents: ReviewDocument[];
  history: HistoryEntry[];
  decided_by: string | null;
  ai_recommendation_at_decision: string | null;
}

// ---------- KYC (specs/customer-service/openapi.yaml) ----------
export type KycStatus = 'NOT_STARTED' | 'PENDING' | 'VERIFIED' | 'REJECTED';
export type KycDocType = 'PAN' | 'AADHAAR' | 'PASSPORT' | 'DRIVING_LICENCE' | 'VOTER_ID';

export interface KycDocument {
  id: string;
  doc_type: KycDocType;
  label: string;
  slot: 'PAN' | 'ID_PROOF';
  filename: string;
  size_bytes: number;
  uploaded_at: string;
  status: 'VERIFIED' | 'REJECTED' | 'NEEDS_REVIEW';
  message: string;
  checks: Check[];
  masked_number: string | null;
}

export interface KycSlot {
  slot: 'PAN' | 'ID_PROOF';
  label: string;
  description: string;
  accepted_types: KycDocType[];
  document: KycDocument | null;
}

export interface KycState {
  status: KycStatus;
  message: string;
  updated_at: string | null;
  slots: KycSlot[];
}

export interface KycReviewDocument extends KycDocument {
  read_method: 'text' | 'pdf-text' | 'ocr' | 'none';
  extracted: Record<string, string>;
  keywords_found: string[];
  flags: string[];
  ai_notes: string[];
  ai_model: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  review_reason: string | null;
}

export interface KycCaseSummary {
  customer_id: string;
  full_name: string;
  email: string;
  kyc_status: KycStatus;
  needs_review: number;
  flags: string[];
  updated_at: string | null;
}

export interface KycCase extends KycCaseSummary {
  date_of_birth: string;
  message: string | null;
  documents: KycReviewDocument[];
}

export interface Cover {
  policy_id: string;
  sum_insured: string;
  approved_so_far: string;
  available_cover: string;
  open_claim_number: string | null;
}
