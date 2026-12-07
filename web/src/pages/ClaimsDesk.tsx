import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { api } from '../api';
import { Empty, ErrorText, Panel, Status } from '../components/Panel';
import { formatDate, formatINR } from '../format';
import { useAction, useLoad } from '../hooks';
import type { ClaimReview, ClaimStatus, ClaimSummary, ReviewDocument } from '../types';

const FILTERS: [ClaimStatus | '', string][] = [
  ['PENDING_APPROVAL', 'Waiting for a decision'],
  ['ACTION_REQUIRED', 'Waiting for the customer'],
  ['AI_REVIEW', 'Being checked by AI'],
  ['APPROVED', 'Approved'],
  ['REJECTED', 'Rejected'],
  ['', 'All claims'],
];

/** Staff: claims queue → AI findings → human decision (BR-CL5, BR-CL6). */
export function ClaimsDesk({ role }: { role: string }) {
  const [status, setStatus] = useState<ClaimStatus | ''>('PENDING_APPROVAL');
  const [open, setOpen] = useState<string | null>(null);
  const load = useCallback(() => api.get<ClaimSummary[]>(`/claims${status ? `?status=${status}` : ''}`), [status]);
  const { data, error, reload } = useLoad(load, []);

  if (open) return <ClaimReviewView id={open} role={role} onBack={() => { setOpen(null); void reload(); }} />;
  return (
    <Panel title="Claims" actions={
      <div className="row">
        <select aria-label="Show" value={status} onChange={(e) => setStatus(e.target.value as ClaimStatus | '')}>
          {FILTERS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <button className="secondary" onClick={() => void reload()}>Refresh</button>
      </div>
    }>
      <p className="hint">AI reads and checks every document and suggests an outcome. Only you can approve or reject a claim.</p>
      <ErrorText error={error} />
      {data.length === 0 && <Empty>No claims here.</Empty>}
      {data.length > 0 && (
        <table>
          <thead><tr><th>Claim</th><th>Customer</th><th>Policy</th><th>Type</th><th>Claimed</th><th>Submitted</th><th>Status</th><th /></tr></thead>
          <tbody>
            {data.map((c) => (
              <tr key={c.id}>
                <td>{c.claim_number}</td><td>{c.customer_name}</td><td>{c.policy_number}</td>
                <td>{c.claim_type.replaceAll('_', ' ').toLowerCase()}</td><td>{formatINR(c.claimed_amount)}</td>
                <td>{formatDate(c.submitted_at)}</td><td><Status value={c.status} /></td>
                <td><button className="secondary" onClick={() => setOpen(c.id)}>Review</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}

function ClaimReviewView({ id, role, onBack }: { id: string; role: string; onBack: () => void }) {
  const load = useCallback(() => api.get<ClaimReview>(`/claims/${id}/review`), [id]);
  const { data: claim, error, reload, setData } = useLoad<ClaimReview | null>(load, null);
  const recheck = useAction();

  useEffect(() => {
    if (claim?.status !== 'AI_REVIEW') return;
    const timer = setTimeout(() => void reload(), 2500);
    return () => clearTimeout(timer);
  }, [claim, reload]);

  if (!claim) return <Panel title="Claim"><ErrorText error={error} /></Panel>;
  const ai = claim.ai;

  async function rerun() {
    const r = await recheck.run(() => api.post<ClaimReview>(`/claims/${id}/revalidate`));
    if (r) setData(r);
  }

  return (
    <Panel title={`Claim ${claim.claim_number}`} actions={<button className="secondary" onClick={onBack}>Back to queue</button>}>
      <div className="review">
        <div className="review-main">
          <div className="claim-head">
            <div>
              <p className="claim-type">{claim.claim_type_label}: {formatINR(claim.claimed_amount)}</p>
              <p className="muted">{claim.customer_name}, policy {claim.policy_number}</p>
            </div>
            <Status value={claim.status} />
          </div>

          <dl className="facts">
            <div><dt>Incident</dt><dd>{formatDate(claim.incident_date)}</dd></div>
            <div><dt>Policy period</dt><dd>{formatDate(claim.policy_start)} to {formatDate(claim.policy_end)}</dd></div>
            <div><dt>Sum insured</dt><dd>{formatINR(claim.sum_insured)}</dd></div>
            <div><dt>Cover left</dt><dd>{formatINR(claim.available_cover)}{Number(claim.approved_so_far) > 0 ? ` (${formatINR(claim.approved_so_far)} already paid)` : ''}</dd></div>
            <div><dt>Nominee</dt><dd>{claim.nominee_name || '—'}</dd></div>
            <div className="full"><dt>Customer's account</dt><dd>{claim.description}</dd></div>
          </dl>

          {ai ? (
            <section className={`ai-box ai-${ai.recommendation.toLowerCase()}`} aria-label="AI assessment">
              <header>
                <h3>{ai.recommendation === 'APPROVE' ? 'AI found no problems' : 'AI suggests a careful review'}</h3>
                <small>Suggested amount {formatINR(ai.suggested_amount)}</small>
              </header>
              <p>{ai.summary}</p>
              {ai.risk_flags.length > 0 && (
                <ul className="flags">
                  {ai.risk_flags.map((f) => <li key={f.code}><strong>{f.code.replaceAll('_', ' ').toLowerCase()}</strong> {f.detail}</li>)}
                </ul>
              )}
              <footer>
                <small>Checked {formatDate(ai.reviewed_at)}{ai.model ? ` with ${ai.model}` : ''}. The AI never decides; you do.</small>
                {(claim.status === 'PENDING_APPROVAL' || claim.status === 'ACTION_REQUIRED') && (
                  <button className="text-button" disabled={recheck.busy} onClick={() => void rerun()}>Run the AI check again</button>
                )}
              </footer>
              <ErrorText error={recheck.error} />
            </section>
          ) : (
            <p className="callout">{claim.status === 'AI_REVIEW' ? 'AI is checking the documents…' : 'Not submitted yet.'}</p>
          )}

          {claim.status === 'PENDING_APPROVAL' ? (
            <DecisionForm claim={claim} role={role} onDecided={setData} />
          ) : claim.decided_at ? (
            <p className="decision-note">
              {claim.status === 'APPROVED' ? `Approved for ${formatINR(claim.approved_amount)}` : 'Rejected'} by {claim.decided_by} on{' '}
              {formatDate(claim.decided_at)}{claim.decision_reason ? `: ${claim.decision_reason}` : '.'}
              {claim.ai_recommendation_at_decision && ` AI had suggested: ${claim.ai_recommendation_at_decision.replace('_', ' ').toLowerCase()}.`}
            </p>
          ) : null}

          <h3 className="section-title">History</h3>
          <ol className="timeline">
            {claim.history.map((h, i) => (
              <li key={i}>
                <Status value={h.to_status} />{' '}
                <small>{h.at.slice(0, 16).replace('T', ' ')} by {h.actor === claim.customer_user_id ? 'the customer' : h.actor}</small>
                {h.note && <p>{h.note}</p>}
              </li>
            ))}
          </ol>
        </div>

        <div className="review-docs">
          <h3 className="section-title">Documents ({claim.documents.length})</h3>
          {claim.documents.length === 0 && <Empty>No documents uploaded.</Empty>}
          {claim.documents.map((d) => <ReviewDoc key={d.id} claimId={id} doc={d} />)}
        </div>
      </div>
    </Panel>
  );
}

type Decision = 'APPROVE' | 'REQUEST_DOCUMENTS' | 'REJECT';

const UNDERWRITER_LIMIT = 200000; // BR-CL12 (server enforces UNDERWRITER_CLAIM_LIMIT)

function DecisionForm({ claim, role, onDecided }: { claim: ClaimReview; role: string; onDecided: (c: ClaimReview) => void }) {
  const [decision, setDecision] = useState<Decision>('APPROVE');
  const [amount, setAmount] = useState(claim.ai?.suggested_amount ?? claim.claimed_amount);
  const [reason, setReason] = useState('');
  const action = useAction();
  const limit = Math.min(Number(claim.claimed_amount), Number(claim.available_cover));
  const value = Number(amount);
  const amountError = decision !== 'APPROVE' ? null
    : Number.isNaN(value) || value <= 0 ? 'Enter an amount greater than 0.'
    : value > limit ? `You can approve at most ${formatINR(limit)} (claimed amount or cover left).`
    : role === 'UNDERWRITER' && value > UNDERWRITER_LIMIT ? `Approvals above ${formatINR(UNDERWRITER_LIMIT)} need an admin.`
    : null;

  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = { decision, reason: reason.trim() || null, approved_amount: decision === 'APPROVE' ? amount : null };
    const result = await action.run(() => api.post<ClaimReview>(`/claims/${claim.id}/decision`, body));
    if (result) onDecided(result);
  }

  const button = {
    APPROVE: `Approve ${formatINR(amount)}`,
    REQUEST_DOCUMENTS: 'Send back to the customer',
    REJECT: 'Reject claim',
  }[decision];

  return (
    <form className="decision" onSubmit={submit}>
      <h3>Your decision</h3>
      <div className="segmented" role="radiogroup" aria-label="Decision">
        {([['APPROVE', 'Approve'], ['REQUEST_DOCUMENTS', 'Ask for documents'], ['REJECT', 'Reject']] as [Decision, string][]).map(([v, l]) => (
          <label key={v} className={decision === v ? 'on' : ''}>
            <input type="radio" name="decision" value={v} checked={decision === v} onChange={() => setDecision(v)} />{l}
          </label>
        ))}
      </div>
      {decision === 'APPROVE' && (
        <label>Amount to approve (₹), up to {formatINR(limit)}
          <input inputMode="decimal" required value={amount} aria-invalid={!!amountError} onChange={(e) => setAmount(e.target.value)} />
          {amountError && <span className="error" role="alert">{amountError}</span>}
        </label>
      )}
      <label>
        {decision === 'APPROVE' ? 'Note for the customer (optional)' : decision === 'REJECT'
          ? 'Reason for rejecting (the customer sees this)' : 'What the customer needs to upload'}
        <textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)}
          required={decision !== 'APPROVE'} minLength={decision === 'APPROVE' ? 0 : 10} maxLength={2000} />
      </label>
      <ErrorText error={action.error} />
      <div><button className={decision === 'REJECT' ? 'danger' : ''} disabled={action.busy || !!amountError}>{button}</button></div>
    </form>
  );
}

const MARK = { PASS: '✓', FAIL: '✕', UNSURE: '?' } as const;
const READ = { text: 'Text file', 'pdf-text': 'PDF text', ocr: 'Read with OCR', none: 'No readable text' };

function ReviewDoc({ claimId, doc }: { claimId: string; doc: ReviewDocument }) {
  const [preview, setPreview] = useState<string | null>(null);
  const action = useAction();
  const path = `/claims/${claimId}/documents/${doc.id}/file`;
  const isImage = /\.(png|jpe?g)$/i.test(doc.filename);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);
  const fields = Object.entries(doc.extracted).filter(([, v]) => v);

  return (
    <article className={`review-doc check-${doc.validation_status.toLowerCase()}`}>
      <header>
        <div>
          <strong>{doc.label}</strong>
          <small>{doc.filename}, {READ[doc.read_method]}{doc.detected_type ? `, looks like: ${doc.detected_type}` : ''}</small>
        </div>
        <Status value={doc.validation_status} />
      </header>
      <p className="check-message">{doc.validation_message}</p>
      {fields.length > 0 && (
        <dl className="extracted">
          {fields.map(([k, v]) => <div key={k}><dt>{k.replaceAll('_', ' ')}</dt><dd>{v}</dd></div>)}
        </dl>
      )}
      <ul className="checks">
        {doc.checks.map((c, i) => (
          <li key={i} className={`mark-${c.result.toLowerCase()}`}>
            <span className="mark" aria-label={c.result.toLowerCase()}>{MARK[c.result]}</span>{c.detail}
          </li>
        ))}
      </ul>
      {doc.ai_notes.length > 0 && <ul className="ai-notes">{doc.ai_notes.map((n, i) => <li key={i}>{n}</li>)}</ul>}
      <div className="row">
        {isImage && !preview && (
          <button className="secondary" disabled={action.busy}
            onClick={() => void action.run(async () => setPreview(await api.blobUrl(path)))}>Show image</button>
        )}
        <button className="secondary" disabled={action.busy}
          onClick={() => void action.run(() => api.download(path, doc.filename))}>Download</button>
      </div>
      {preview && <img className="doc-preview" src={preview} alt={doc.label} />}
      <ErrorText error={action.error} />
    </article>
  );
}
