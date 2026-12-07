import { useCallback, useState, type FormEvent } from 'react';
import { api } from '../api';
import { Empty, ErrorText, Panel } from '../components/Panel';
import { formatDate } from '../format';
import { useAction, useLoad } from '../hooks';
import type { DocumentSummary, FeedbackReview, ProductCode } from '../types';

function size(bytes: number) {
  return bytes > 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

/** Admin: upload policy wordings to Azure Blob Storage for the assistant, and review answer feedback. */
export function KnowledgePanel() {
  const loadDocs = useCallback(() => api.get<DocumentSummary[]>('/documents?doc_type=POLICY_WORDING&limit=100'), []);
  const loadFeedback = useCallback(() => api.get<FeedbackReview[]>('/assistant/feedback'), []);
  const docs = useLoad(loadDocs, []);
  const feedback = useLoad(loadFeedback, []);
  const [product, setProduct] = useState<ProductCode>('HEALTH');
  const [title, setTitle] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const action = useAction();

  async function upload(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setDone(null);
    const form = new FormData();
    form.append('file', file);
    form.append('product_code', product);
    form.append('title', title);
    const doc = await action.run(() => api.upload<DocumentSummary>('/documents/upload', form));
    if (doc) {
      setDone(`Uploaded "${doc.title}" (version ${doc.version}). The assistant can use it now.`);
      setTitle('');
      setFile(null);
      (e.target as HTMLFormElement).reset();
      await docs.reload();
    }
  }

  return (
    <>
      <Panel title="Policy wordings for the assistant">
        <p className="hint">
          Files are stored in Azure Blob Storage, split into passages and indexed for search. Uploading a file with the same
          product and title replaces the previous version. PDF, Markdown or text, up to 10 MB; scanned PDFs need text first.
        </p>
        <form className="grid" onSubmit={upload}>
          <label>
            Product
            <select value={product} onChange={(e) => setProduct(e.target.value as ProductCode)}>
              <option value="TERM_LIFE">Term Life Protect</option>
              <option value="HEALTH">Health Shield</option>
              <option value="MOTOR">Motor Secure</option>
            </select>
          </label>
          <label>
            Title
            <input value={title} onChange={(e) => setTitle(e.target.value)} required minLength={3} maxLength={150}
              placeholder="Health Shield policy wording 2026" />
          </label>
          <label>
            File
            <input type="file" accept=".pdf,.md,.txt" onChange={(e) => setFile(e.target.files?.[0] ?? null)} required />
          </label>
          <div className="full">
            <ErrorText error={action.error} />
            {done && <p className="ok">{done}</p>}
            <button disabled={action.busy || !file}>{action.busy ? 'Uploading…' : 'Upload and index'}</button>
          </div>
        </form>
        {docs.data.length === 0 ? (
          <Empty>No policy wordings yet. Upload one so the assistant can answer cover questions.</Empty>
        ) : (
          <table>
            <thead><tr><th>Title</th><th>Product</th><th>File</th><th>Version</th><th>Uploaded</th><th /></tr></thead>
            <tbody>
              {docs.data.map((d) => (
                <tr key={d.id}>
                  <td>{d.title}</td>
                  <td>{d.product_code}</td>
                  <td>{d.source_file} <small className="muted">({size(d.size_bytes)})</small></td>
                  <td>v{d.version}</td>
                  <td>{formatDate(d.created_at)}</td>
                  <td>
                    <button type="button" className="text-button"
                      onClick={() => void api.download(`/documents/${d.id}/file`, d.source_file ?? 'document')}>
                      Download
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>

      <Panel title="Answer feedback" actions={<button className="secondary" onClick={() => void feedback.reload()}>Refresh</button>}>
        <ErrorText error={feedback.error} />
        {feedback.data.length === 0 && <Empty>No feedback yet. Ratings from the assistant appear here for review.</Empty>}
        <ul className="feedback-list">
          {feedback.data.map((f) => (
            <li key={f.id} className={f.rating === 'DOWN' ? 'down' : 'up'}>
              <div className="feedback-meta">
                <strong>{f.rating === 'UP' ? 'Helpful' : 'Not helpful'}</strong>
                <small>{formatDate(f.created_at)}, model {f.model ?? 'not called'}</small>
              </div>
              <p className="feedback-q">{f.question}</p>
              <p className="answer-text small">{f.answer}</p>
              {f.comment && <p className="feedback-comment">“{f.comment}”</p>}
            </li>
          ))}
        </ul>
      </Panel>
    </>
  );
}
