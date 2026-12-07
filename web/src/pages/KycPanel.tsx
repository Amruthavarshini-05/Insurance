import { useCallback, useState } from 'react';
import { api, ApiError } from '../api';
import { ErrorText, Panel, Status } from '../components/Panel';
import { fileSize, formatDate } from '../format';
import { useAction, useLoad } from '../hooks';
import type { KycDocType, KycSlot, KycState } from '../types';

const ACCEPT = '.pdf,.jpg,.jpeg,.png,.txt';
const TYPE_LABELS: Record<KycDocType, string> = {
  PAN: 'PAN card',
  AADHAAR: 'Aadhaar card',
  PASSPORT: 'Passport',
  DRIVING_LICENCE: 'Driving licence',
  VOTER_ID: 'Voter ID',
};
const MARK = { PASS: '✓', FAIL: '✕', UNSURE: '?' } as const;

/** Customer: upload PAN + one ID proof; each file is checked straight away (BR-K2..K7). */
export function KycPanel({ onVerified }: { onVerified?: () => void }) {
  const load = useCallback(async () => {
    try {
      return await api.get<KycState>('/customers/me/kyc');
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }
  }, []);
  const { data, error, reload } = useLoad<KycState | null>(load, null);

  if (data === null) {
    return (
      <Panel title="KYC">
        <ErrorText error={error} />
        <p className="callout">Save your profile first. Your KYC documents are checked against your profile name and date of birth.</p>
      </Panel>
    );
  }
  return (
    <Panel title="KYC verification" actions={<Status value={data.status} />}>
      <p className={`claim-message kyc-${data.status.toLowerCase()}`} role="status">{data.message}</p>
      <p className="hint">
        We read each document, check the ID number's format, the issuing authority, your name and date of birth. ID numbers are
        stored masked: only the last 4 characters are kept visible.
      </p>
      <ol className="checklist">
        {data.slots.map((slot) => (
          <KycSlotRow key={slot.slot} slot={slot} onUploaded={async () => {
            await reload();
            onVerified?.();
          }} />
        ))}
      </ol>
      {data.status === 'VERIFIED' && <p className="hint">KYC is complete. You can apply for policies from Get a quote.</p>}
    </Panel>
  );
}

function verdict(slot: KycSlot, busy: boolean): [string, string] {
  if (busy) return ['checking', 'Checking…'];
  const d = slot.document;
  if (!d) return ['missing', 'Not uploaded'];
  return ({ VERIFIED: ['valid', 'Verified'], REJECTED: ['invalid', 'Not accepted'], NEEDS_REVIEW: ['unverified', 'Being reviewed'] } as const)[d.status] as [string, string];
}

function KycSlotRow({ slot, onUploaded }: { slot: KycSlot; onUploaded: () => Promise<void> }) {
  const [docType, setDocType] = useState<KycDocType>(slot.document?.doc_type ?? slot.accepted_types[0]);
  const action = useAction();
  const [state, label] = verdict(slot, action.busy);
  const doc = slot.document;

  async function upload(file: File | undefined) {
    if (!file) return;
    if (file.size > 10 * 1024 * 1024) {
      action.setError('The file is larger than 10 MB');
      return;
    }
    const form = new FormData();
    form.append('doc_type', docType);
    form.append('file', file);
    const ok = await action.run(() => api.upload('/customers/me/kyc/documents', form));
    if (ok) await onUploaded();
  }

  return (
    <li className={`check-item check-${state}`}>
      <div className="check-top">
        <div>
          <strong>{slot.label}</strong>
          <small>{slot.description}</small>
        </div>
        <span className="verdict">{label}</span>
      </div>
      {doc && !action.busy && (
        <div className="check-body">
          <p className="file-line">
            {doc.label}{doc.masked_number ? `, number ${doc.masked_number}` : ''} <small>{doc.filename}, {fileSize(doc.size_bytes)}, {formatDate(doc.uploaded_at)}</small>
          </p>
          <p className="check-message">{doc.message}</p>
          <ul className="checks">
            {doc.checks.map((c, i) => (
              <li key={i} className={`mark-${c.result.toLowerCase()}`}>
                <span className="mark" aria-label={c.result.toLowerCase()}>{MARK[c.result]}</span>{c.detail}
              </li>
            ))}
          </ul>
        </div>
      )}
      {action.busy && <p className="check-message"><span className="dots" aria-hidden="true" /> Reading the document and checking it…</p>}
      <ErrorText error={action.error} />
      {doc?.status !== 'VERIFIED' && (
        <div className="row upload-row">
          {slot.accepted_types.length > 1 && (
            <label className="inline-select">Document
              <select value={docType} onChange={(e) => setDocType(e.target.value as KycDocType)} disabled={action.busy}>
                {slot.accepted_types.map((t) => <option key={t} value={t}>{TYPE_LABELS[t]}</option>)}
              </select>
            </label>
          )}
          <label className={`upload${action.busy ? ' busy' : ''}`}>
            <input type="file" accept={ACCEPT} disabled={action.busy}
              onChange={(e) => { void upload(e.target.files?.[0]); e.target.value = ''; }} />
            <span>{doc ? 'Upload again' : `Upload ${slot.accepted_types.length > 1 ? TYPE_LABELS[docType].toLowerCase() : 'PAN card'}`}</span>
            <small>PDF, JPG, PNG or TXT, up to 10 MB</small>
          </label>
        </div>
      )}
    </li>
  );
}
