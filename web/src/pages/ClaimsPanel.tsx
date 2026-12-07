import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import { api } from '../api';
import { Empty, ErrorText, Panel, Status } from '../components/Panel';
import { fileSize, formatDate, formatINR } from '../format';
import { useAction, useLoad } from '../hooks';
import type { ChecklistItem, Claim, ClaimSummary, ClaimTypeRequirement, Cover, Policy } from '../types';

const ACCEPT = '.pdf,.jpg,.jpeg,.png,.txt';
const EDITABLE = new Set(['DRAFT', 'ACTION_REQUIRED']);

/** Customer: file a claim, upload the documents it asks for, see the AI check of each one, submit. */
export function ClaimsPanel() {
  const [view, setView] = useState<string | 'new' | null>(null);
  const load = useCallback(() => api.get<ClaimSummary[]>('/claims'), []);
  const { data, error, reload } = useLoad(load, []);
  const back = () => {
    setView(null);
    void reload();
  };

  if (view === 'new') return <NewClaim onCancel={back} onCreated={(id) => setView(id)} />;
  if (view) return <ClaimDetail id={view} onBack={back} />;
  return (
    <Panel title="Your claims" actions={<button onClick={() => setView('new')}>File a claim</button>}>
      <p className="hint">
        File a claim on an active policy. We'll ask for the documents your claim needs and check each one as you upload
        it. A claims officer makes the final decision.
      </p>
      <ErrorText error={error} />
      {data.length === 0 && <Empty>You haven't filed any claims.</Empty>}
      {data.length > 0 && (
        <table>
          <thead><tr><th>Claim</th><th>Policy</th><th>Type</th><th>Claimed</th><th>Filed</th><th>Status</th><th /></tr></thead>
          <tbody>
            {data.map((c) => (
              <tr key={c.id}>
                <td>{c.claim_number}</td><td>{c.policy_number}</td><td>{c.claim_type.replaceAll('_', ' ').toLowerCase()}</td>
                <td>{formatINR(c.claimed_amount)}</td><td>{formatDate(c.created_at)}</td><td><Status value={c.status} /></td>
                <td><button className="secondary" onClick={() => setView(c.id)}>Open</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}

function NewClaim({ onCancel, onCreated }: { onCancel: () => void; onCreated: (id: string) => void }) {
  const loadPolicies = useCallback(async () => (await api.get<Policy[]>('/policies')).filter((p) => p.status === 'ACTIVE'), []);
  const loadRequirements = useCallback(() => api.get<ClaimTypeRequirement[]>('/claims/requirements'), []);
  const policies = useLoad(loadPolicies, []);
  const requirements = useLoad(loadRequirements, []);
  const [form, setForm] = useState({ policy_id: '', claim_type: '', incident_date: '', claimed_amount: '', description: '' });
  const action = useAction();

  const policy = policies.data.find((p) => p.id === form.policy_id) ?? policies.data[0];
  const types = useMemo(
    () => requirements.data.filter((r) => r.product_code === policy?.product_code),
    [requirements.data, policy],
  );
  const type = types.find((t) => t.claim_type === form.claim_type) ?? types[0];
  const set = (k: keyof typeof form, v: string) => setForm({ ...form, [k]: v });
  const [cover, setCover] = useState<Cover | null>(null);
  useEffect(() => {
    if (!policy) return;
    let live = true;
    api.get<Cover>(`/claims/cover?policy_id=${encodeURIComponent(policy.id)}`).then((c) => live && setCover(c)).catch(() => live && setCover(null));
    return () => { live = false; };
  }, [policy]);
  // BR-CL2 / BR-CL11 in the form: the amount can't exceed the cover left on the policy
  const claimed = Number(form.claimed_amount);
  const available = cover ? Number(cover.available_cover) : null;
  const amountError = form.claimed_amount === '' ? null
    : Number.isNaN(claimed) || claimed <= 0 ? 'Enter an amount greater than 0.'
    : available !== null && claimed > available
      ? Number(cover?.approved_so_far) > 0
        ? `${formatINR(cover?.approved_so_far)} has already been paid on this policy, so you can claim up to ${formatINR(available)}.`
        : `Your policy covers up to ${formatINR(available)}. You entered ${formatINR(claimed)}.`
      : null;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!policy || !type) return;
    const claim = await action.run(() =>
      api.post<Claim>('/claims', { ...form, policy_id: policy.id, claim_type: type.claim_type }),
    );
    if (claim) onCreated(claim.id);
  }

  return (
    <Panel title="File a claim" actions={<button className="secondary" onClick={onCancel}>Back to claims</button>}>
      <ErrorText error={policies.error ?? requirements.error} />
      {!policies.loading && policies.data.length === 0 ? (
        <Empty>You need an active policy to file a claim.</Empty>
      ) : (
        <form onSubmit={submit} className="claim-form">
          <div className="grid">
            <label>Policy
              <select value={policy?.id ?? ''} onChange={(e) => setForm({ ...form, policy_id: e.target.value, claim_type: '' })}>
                {policies.data.map((p) => (
                  <option key={p.id} value={p.id}>{p.policy_number}, {p.product_code.replace('_', ' ').toLowerCase()}</option>
                ))}
              </select>
            </label>
            <label>What happened
              <select value={type?.claim_type ?? ''} onChange={(e) => set('claim_type', e.target.value)}>
                {types.map((t) => <option key={t.claim_type} value={t.claim_type}>{t.label}</option>)}
              </select>
            </label>
            <label>Date of the incident
              <input type="date" required value={form.incident_date} max={new Date().toISOString().slice(0, 10)}
                onChange={(e) => set('incident_date', e.target.value)} />
            </label>
            <label>Amount you're claiming (₹)
              <input inputMode="decimal" required value={form.claimed_amount} placeholder="40000" aria-invalid={!!amountError}
                onChange={(e) => set('claimed_amount', e.target.value)} />
              {amountError && <span className="error" role="alert">{amountError}</span>}
            </label>
            <label className="full">Tell us what happened
              <textarea rows={3} required minLength={10} maxLength={2000} value={form.description}
                onChange={(e) => set('description', e.target.value)} />
            </label>
          </div>
          {policy && (
            <p className="hint">
              Cover {formatINR(policy.sum_insured)}
              {cover && Number(cover.approved_so_far) > 0 && <>, of which {formatINR(cover.approved_so_far)} is already paid: <strong>{formatINR(cover.available_cover)} left</strong></>},{' '}
              {formatDate(policy.start_date)} to {formatDate(policy.end_date)}. The incident must fall inside these dates.
            </p>
          )}
          {cover?.open_claim_number && (
            <p className="callout">Claim {cover.open_claim_number} on this policy is still open. Finish it from Your claims before filing another.</p>
          )}
          {type && (
            <div className="needs">
              <h3>Documents you'll upload next</h3>
              <ul>
                {type.documents.map((d) => (
                  <li key={d.doc_type}>
                    <strong>{d.label}</strong>{!d.required && <span className="optional">optional</span>}
                    <small>{d.description}</small>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <ErrorText error={action.error} />
          <div><button disabled={action.busy || !type || !!amountError || !!cover?.open_claim_number}>Start claim</button></div>
        </form>
      )}
    </Panel>
  );
}

function ClaimDetail({ id, onBack }: { id: string; onBack: () => void }) {
  const load = useCallback(() => api.get<Claim>(`/claims/${id}`), [id]);
  const { data: claim, error, reload, setData } = useLoad<Claim | null>(load, null);
  const submitAction = useAction();

  // the AI review runs in the background after submit: check again until it finishes
  useEffect(() => {
    if (claim?.status !== 'AI_REVIEW') return;
    const timer = setTimeout(() => void reload(), 2500);
    return () => clearTimeout(timer);
  }, [claim, reload]);

  if (!claim) return <Panel title="Claim"><ErrorText error={error} /></Panel>;
  const editable = EDITABLE.has(claim.status);
  const blocking = claim.checklist.filter((i) => i.required && (!i.document || i.document.validation_status === 'INVALID'));

  async function submit() {
    const result = await submitAction.run(() => api.post<Claim>(`/claims/${id}/submit`));
    if (result) setData(result);
  }

  return (
    <Panel title={`Claim ${claim.claim_number}`} actions={<button className="secondary" onClick={onBack}>Back to claims</button>}>
      <div className="claim-head">
        <div>
          <p className="claim-type">{claim.claim_type_label} on {claim.policy_number}</p>
          <p className="muted">
            Incident {formatDate(claim.incident_date)}, claimed {formatINR(claim.claimed_amount)}
          </p>
        </div>
        <Status value={claim.status} />
      </div>
      <p className={`claim-message claim-message-${claim.status.toLowerCase()}`} role="status">
        {claim.status === 'AI_REVIEW' && <span className="dots" aria-hidden="true" />} {claim.status_message}
      </p>
      {claim.action_message && <p className="callout">{claim.action_message}</p>}
      {claim.decided_at && claim.decision_reason && (
        <p className="decision-note">Claims officer's note: {claim.decision_reason}</p>
      )}

      <ol className="checklist">
        {claim.checklist.map((item) => (
          <ChecklistRow key={item.doc_type} claimId={id} item={item} editable={editable} onUploaded={reload} />
        ))}
      </ol>

      {editable && (
        <div className="submit-bar">
          <ErrorText error={submitAction.error} />
          <p className="hint">
            {blocking.length === 0
              ? 'Everything required is uploaded. Submit to send your claim for review.'
              : `Still needed: ${blocking.map((i) => i.label).join(', ')}.`}
          </p>
          <button disabled={blocking.length > 0 || submitAction.busy} onClick={() => void submit()}>
            {claim.status === 'ACTION_REQUIRED' ? 'Submit again' : 'Submit claim'}
          </button>
        </div>
      )}
    </Panel>
  );
}

function verdict(item: ChecklistItem, checking: boolean): [string, string] {
  if (checking) return ['checking', 'Checking…'];
  if (!item.document) return ['missing', item.required ? 'Not uploaded' : 'Optional'];
  return {
    VALID: ['valid', 'Checked'],
    INVALID: ['invalid', 'Needs fixing'],
    UNVERIFIED: ['unverified', 'Officer will check'],
  }[item.document.validation_status] as [string, string];
}

const MARK = { PASS: '✓', FAIL: '✕', UNSURE: '?' } as const;

function ChecklistRow({ claimId, item, editable, onUploaded }: {
  claimId: string; item: ChecklistItem; editable: boolean; onUploaded: () => Promise<void>;
}) {
  const action = useAction();
  const [state, label] = verdict(item, action.busy);
  const doc = item.document;

  async function upload(file: File | undefined) {
    if (!file) return;
    if (file.size > 10 * 1024 * 1024) {
      action.setError('The file is larger than 10 MB');
      return;
    }
    const form = new FormData();
    form.append('doc_type', item.doc_type);
    form.append('file', file);
    const ok = await action.run(() => api.upload(`/claims/${claimId}/documents`, form));
    if (ok) await onUploaded();
  }

  return (
    <li className={`check-item check-${state}`}>
      <div className="check-top">
        <div>
          <strong>{item.label}</strong>{!item.required && <span className="optional">optional</span>}
          <small>{item.description}</small>
        </div>
        <span className="verdict">{label}</span>
      </div>
      {doc && !action.busy && (
        <div className="check-body">
          <p className="file-line">{doc.filename} <small>{fileSize(doc.size_bytes)}</small></p>
          <p className="check-message">{doc.validation_message}</p>
          {doc.checks.length > 0 && (
            <ul className="checks">
              {doc.checks.map((c, i) => (
                <li key={i} className={`mark-${c.result.toLowerCase()}`}>
                  <span className="mark" aria-label={c.result.toLowerCase()}>{MARK[c.result]}</span>{c.detail}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {action.busy && <p className="check-message"><span className="dots" aria-hidden="true" /> Reading the document and checking it…</p>}
      <ErrorText error={action.error} />
      {editable && (
        <label className={`upload${action.busy ? ' busy' : ''}`}>
          <input type="file" accept={ACCEPT} disabled={action.busy}
            onChange={(e) => { void upload(e.target.files?.[0]); e.target.value = ''; }} />
          <span>{doc ? 'Replace file' : 'Upload file'}</span>
          <small>PDF, JPG, PNG or TXT, up to 10 MB</small>
        </label>
      )}
    </li>
  );
}
