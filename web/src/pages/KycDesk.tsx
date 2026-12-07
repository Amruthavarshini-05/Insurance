import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { api } from '../api';
import { Empty, ErrorText, Panel, Status } from '../components/Panel';
import { formatDate } from '../format';
import { useAction, useLoad } from '../hooks';
import type { KycCase, KycCaseSummary, KycReviewDocument } from '../types';

const FILTERS: [string, string][] = [
  ['needs_review=true', 'Waiting for review'],
  ['status=REJECTED', 'Rejected'],
  ['status=PENDING', 'In progress'],
  ['status=VERIFIED', 'Verified'],
  ['', 'All customers'],
];
const FLAG_TEXT: Record<string, string> = {
  DUPLICATE_ID: 'ID number already used by another customer',
  AI_MISMATCH: 'AI read a different number than the pattern match; AI result ignored',
  AI_SUSPICIOUS: 'AI noticed signs of editing',
  PROMPT_INJECTION: 'Document text tries to instruct the AI',
};
const MARK = { PASS: '✓', FAIL: '✕', UNSURE: '?' } as const;
const READ = { text: 'Text file', 'pdf-text': 'PDF text', ocr: 'Read with OCR', none: 'No readable text' };

/** Staff: KYC documents the checks couldn't settle, decided by a person (BR-K8). */
export function KycDesk() {
  const [filter, setFilter] = useState('needs_review=true');
  const [open, setOpen] = useState<string | null>(null);
  const load = useCallback(() => api.get<KycCaseSummary[]>(`/kyc${filter ? `?${filter}` : ''}`), [filter]);
  const { data, error, reload } = useLoad(load, []);

  if (open) return <KycCaseView id={open} onBack={() => { setOpen(null); void reload(); }} />;
  return (
    <Panel title="KYC reviews" actions={
      <div className="row">
        <select aria-label="Show" value={filter} onChange={(e) => setFilter(e.target.value)}>
          {FILTERS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <button className="secondary" onClick={() => void reload()}>Refresh</button>
      </div>
    }>
      <p className="hint">Documents are checked by pattern and keyword rules and read by AI. Anything uncertain waits here for a person.</p>
      <ErrorText error={error} />
      {data.length === 0 && <Empty>Nothing here.</Empty>}
      {data.length > 0 && (
        <table>
          <thead><tr><th>Customer</th><th>Email</th><th>KYC</th><th>To review</th><th>Flags</th><th>Updated</th><th /></tr></thead>
          <tbody>
            {data.map((c) => (
              <tr key={c.customer_id}>
                <td>{c.full_name}</td><td>{c.email}</td><td><Status value={c.kyc_status} /></td><td>{c.needs_review}</td>
                <td>{c.flags.map((f) => f.replaceAll('_', ' ').toLowerCase()).join(', ') || '—'}</td>
                <td>{formatDate(c.updated_at)}</td>
                <td><button className="secondary" onClick={() => setOpen(c.customer_id)}>Review</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}

function KycCaseView({ id, onBack }: { id: string; onBack: () => void }) {
  const load = useCallback(() => api.get<KycCase>(`/kyc/${id}`), [id]);
  const { data, error, setData } = useLoad<KycCase | null>(load, null);
  if (!data) return <Panel title="KYC"><ErrorText error={error} /></Panel>;
  return (
    <Panel title={`KYC: ${data.full_name}`} actions={<button className="secondary" onClick={onBack}>Back to list</button>}>
      <div className="claim-head">
        <p className="muted">{data.email}, born {data.date_of_birth}. {data.message}</p>
        <Status value={data.kyc_status} />
      </div>
      <div className="review-docs">
        {data.documents.length === 0 && <Empty>No documents uploaded.</Empty>}
        {data.documents.map((d) => <KycDoc key={d.id} customerId={id} doc={d} onDecided={setData} />)}
      </div>
    </Panel>
  );
}

function KycDoc({ customerId, doc, onDecided }: { customerId: string; doc: KycReviewDocument; onDecided: (c: KycCase) => void }) {
  const [reason, setReason] = useState('');
  const [preview, setPreview] = useState<string | null>(null);
  const action = useAction();
  const path = `/kyc/${customerId}/documents/${doc.id}/file`;
  const isImage = /\.(png|jpe?g)$/i.test(doc.filename);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);
  const state = { VERIFIED: 'valid', REJECTED: 'invalid', NEEDS_REVIEW: 'unverified' }[doc.status];

  async function decide(e: FormEvent, decision: 'APPROVE' | 'REJECT') {
    e.preventDefault();
    const r = await action.run(() => api.post<KycCase>(`/kyc/${customerId}/documents/${doc.id}/decision`, { decision, reason }));
    if (r) onDecided(r);
  }

  return (
    <article className={`review-doc check-${state}`}>
      <header>
        <div>
          <strong>{doc.label}{doc.masked_number ? ` ${doc.masked_number}` : ''}</strong>
          <small>{doc.filename}, {READ[doc.read_method]}, uploaded {formatDate(doc.uploaded_at)}{doc.ai_model ? `, read by ${doc.ai_model}` : ''}</small>
        </div>
        <Status value={doc.status} />
      </header>
      <p className="check-message">{doc.message}</p>
      {doc.flags.length > 0 && (
        <ul className="flags">{doc.flags.map((f) => <li key={f}><strong>{f.replaceAll('_', ' ').toLowerCase()}</strong> {FLAG_TEXT[f] ?? ''}</li>)}</ul>
      )}
      {Object.keys(doc.extracted).length > 0 && (
        <dl className="extracted">
          {Object.entries(doc.extracted).map(([k, v]) => <div key={k}><dt>{k.replaceAll('_', ' ')}</dt><dd>{v}</dd></div>)}
          {doc.keywords_found.length > 0 && <div><dt>issuer text found</dt><dd>{doc.keywords_found.join(', ')}</dd></div>}
        </dl>
      )}
      <ul className="checks">
        {doc.checks.map((c, i) => (
          <li key={i} className={`mark-${c.result.toLowerCase()}`}><span className="mark" aria-label={c.result.toLowerCase()}>{MARK[c.result]}</span>{c.detail}</li>
        ))}
      </ul>
      {doc.ai_notes.length > 0 && <ul className="ai-notes">{doc.ai_notes.map((n, i) => <li key={i}>{n}</li>)}</ul>}
      {doc.reviewed_by && <p className="decision-note">Decided by {doc.reviewed_by} on {formatDate(doc.reviewed_at)}: {doc.review_reason}</p>}
      <div className="row">
        {isImage && !preview && (
          <button className="secondary" disabled={action.busy} onClick={() => void action.run(async () => setPreview(await api.blobUrl(path)))}>Show image</button>
        )}
        <button className="secondary" disabled={action.busy} onClick={() => void action.run(() => api.download(path, doc.filename))}>Download</button>
      </div>
      {preview && <img className="doc-preview" src={preview} alt={doc.label} />}
      {doc.status === 'NEEDS_REVIEW' && (
        <form className="decision" onSubmit={(e) => void decide(e, 'APPROVE')}>
          <label>Reason (the customer sees it if you reject)
            <textarea rows={2} required minLength={10} maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)} />
          </label>
          <div className="row">
            <button disabled={action.busy}>Verify document</button>
            <button type="button" className="danger" disabled={action.busy || reason.trim().length < 10}
              onClick={(e) => void decide(e as unknown as FormEvent, 'REJECT')}>Reject document</button>
          </div>
        </form>
      )}
      <ErrorText error={action.error} />
    </article>
  );
}
