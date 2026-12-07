import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { ApiError, api, type Session } from '../api';
import { CATALOG, inrWords } from '../catalog';
import { Markdown } from '../components/Markdown';
import { Empty, ErrorText, Panel, Status } from '../components/Panel';
import { formatDate, formatINR } from '../format';
import { useAction, useLoad } from '../hooks';
import type { Cover, Customer, DocumentFull, DocumentSummary, Payment, Policy, Quote, SearchResult } from '../types';
import { AssistantPanel } from './AssistantPanel';
import { ClaimsPanel } from './ClaimsPanel';
import { KycPanel } from './KycPanel';
import { CustomerHome, PolicyCard } from './CustomerHome';
import { NotificationsPanel } from './NotificationsPanel';
import { ProductExplorer } from './ProductExplorer';

type Tab = 'home' | 'plans' | 'policies' | 'claims' | 'kyc' | 'profile' | 'assistant' | 'documents' | 'notifications';

export function CustomerPage({ session }: { session: Session }) {
  const [tab, setTab] = useState<Tab>('home');
  const tabs: [Tab, string][] = [
    ['home', 'Home'],
    ['plans', 'Plans'],
    ['policies', 'My policies'],
    ['claims', 'Claims'],
    ['kyc', 'KYC'],
    ['profile', 'Profile'],
    ['assistant', 'Ask Acme'],
    ['documents', 'Documents'],
    ['notifications', 'Notifications'],
  ];
  return (
    <>
      <nav className="tabs">
        {tabs.map(([key, label]) => (
          <button key={key} className={tab === key ? 'active' : ''} onClick={() => setTab(key)}>
            {label}
          </button>
        ))}
      </nav>
      {tab === 'home' && <CustomerHome go={setTab} />}
      {tab === 'plans' && (
        <ProductExplorer onApplied={() => setTab('policies')} onGoToKyc={() => setTab('kyc')} onGoToProfile={() => setTab('profile')} />
      )}
      {tab === 'profile' && <ProfilePanel />}
      {tab === 'kyc' && <KycPanel />}
      {tab === 'policies' && <PoliciesPanel />}
      {tab === 'claims' && <ClaimsPanel />}
      {tab === 'assistant' && <AssistantPanel session={session} />}
      {tab === 'documents' && <DocumentsPanel />}
      {tab === 'notifications' && <NotificationsPanel />}
    </>
  );
}

const EMPTY_PROFILE = {
  full_name: '', date_of_birth: '', phone: '+91', address_line: '', city: '', state: '', postal_code: '',
  occupation_class: 'LOW', smoker: false,
};

function ProfilePanel() {
  const load = useCallback(async () => {
    try {
      return await api.get<Customer>('/customers/me');
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }
  }, []);
  const { data: existing, setData } = useLoad<Customer | null>(load, null);
  const [form, setForm] = useState<typeof EMPTY_PROFILE | null>(null);
  const values = form ?? (existing ? { ...EMPTY_PROFILE, ...existing } : EMPTY_PROFILE);
  const { error, busy, run } = useAction();
  const [saved, setSaved] = useState(false);
  const set = (k: string, v: string | boolean) => setForm({ ...values, [k]: v });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaved(false);
    const { date_of_birth, ...update } = values;
    const pick = (({ full_name, phone, address_line, city, state, postal_code, occupation_class, smoker }) =>
      ({ full_name, phone, address_line, city, state, postal_code, occupation_class, smoker }))(update);
    const result = await run(() =>
      existing ? api.put<Customer>('/customers/me', pick) : api.post<Customer>('/customers/me', { ...pick, date_of_birth }),
    );
    if (result) {
      setData(result);
      setForm(null);
      setSaved(true);
    }
  }

  return (
    <Panel title={existing ? `Your profile (age ${existing.age})` : 'Complete your profile'}>
      <p className="hint">Your age, smoking status and occupation are used to price your quotes.</p>
      <form className="grid" onSubmit={submit}>
        <label>Full name<input value={values.full_name} onChange={(e) => set('full_name', e.target.value)} required /></label>
        <label>
          Date of birth
          <input type="date" value={values.date_of_birth} disabled={Boolean(existing)}
            onChange={(e) => set('date_of_birth', e.target.value)} required />
        </label>
        <label>Mobile (+91…)<input value={values.phone} onChange={(e) => set('phone', e.target.value)} required /></label>
        <label>Address<input value={values.address_line} onChange={(e) => set('address_line', e.target.value)} required /></label>
        <label>City<input value={values.city} onChange={(e) => set('city', e.target.value)} required /></label>
        <label>State<input value={values.state} onChange={(e) => set('state', e.target.value)} required /></label>
        <label>PIN code<input value={values.postal_code} onChange={(e) => set('postal_code', e.target.value)} required /></label>
        <label>
          Occupation risk
          <select value={values.occupation_class} onChange={(e) => set('occupation_class', e.target.value)}>
            <option value="LOW">Low (office / desk)</option>
            <option value="MEDIUM">Medium (field work)</option>
            <option value="HIGH">High (hazardous)</option>
          </select>
        </label>
        <label className="check">
          <input type="checkbox" checked={values.smoker} onChange={(e) => set('smoker', e.target.checked)} /> I smoke or use tobacco
        </label>
        <div className="full">
          <ErrorText error={error} />
          {saved && <p className="ok">Profile saved.</p>}
          <button disabled={busy}>{existing ? 'Save changes' : 'Create profile'}</button>
        </div>
      </form>
    </Panel>
  );
}

/** Cover left on each active policy (BR-CL11). */
function useCovers(policies: Policy[]): Record<string, Cover> {
  const [covers, setCovers] = useState<Record<string, Cover>>({});
  useEffect(() => {
    let live = true;
    const active = policies.filter((p) => p.status === 'ACTIVE');
    void Promise.all(active.map((p) => api.get<Cover>(`/claims/cover?policy_id=${encodeURIComponent(p.id)}`).then((c) => [p.id, c] as const).catch(() => null)))
      .then((rows) => { if (live) setCovers(Object.fromEntries(rows.filter((r) => r !== null))); });
    return () => { live = false; };
  }, [policies]);
  return covers;
}

function PoliciesPanel() {
  const loadPolicies = useCallback(() => api.get<Policy[]>('/policies'), []);
  const loadQuotes = useCallback(() => api.get<Quote[]>('/quotes'), []);
  const policies = useLoad(loadPolicies, []);
  const quotes = useLoad(loadQuotes, []);
  const [paying, setPaying] = useState<Policy | null>(null);
  const covers = useCovers(policies.data);
  const [method, setMethod] = useState('UPI');
  const [token, setToken] = useState('tok_demo_success');
  const [result, setResult] = useState<Payment | null>(null);
  const { error, busy, run } = useAction();

  async function pay(e: FormEvent) {
    e.preventDefault();
    if (!paying) return;
    const p = await run(() =>
      api.post<Payment>('/payments', { policy_id: paying.id, method, payment_token: token }, { 'Idempotency-Key': crypto.randomUUID() }),
    );
    if (p) {
      setResult(p);
      if (p.status === 'SUCCEEDED') {
        setPaying(null);
        setTimeout(() => void policies.reload(), 1500); // activation is event-driven
      }
    }
  }

  return (
    <>
      <Panel title="My policies" actions={<button className="secondary" onClick={() => void policies.reload()}>Refresh</button>}>
        <ErrorText error={policies.error} />
        {policies.data.length === 0 && <Empty>No applications yet. Open Plans to choose your cover.</Empty>}
        <div className="policy-grid">
          {policies.data.map((p) => (
            <PolicyCard key={p.id} policy={p} cover={covers[p.id]}>
              {p.status === 'APPROVED' && <button onClick={() => { setPaying(p); setResult(null); }}>Pay {formatINR(p.annual_premium)}</button>}
            </PolicyCard>
          ))}
        </div>
        {result && (
          <p className={result.status === 'SUCCEEDED' ? 'ok' : 'error'}>
            Payment {result.status.toLowerCase()} {result.failure_reason ? `— ${result.failure_reason}` : `(${formatINR(result.amount)})`}
          </p>
        )}
        {paying && (
          <form className="grid pay" onSubmit={pay}>
            <p className="full">
              Pay {formatINR(paying.annual_premium)} for {paying.policy_number}. Card details are collected by the payment
              provider; this demo uses a provider token.
            </p>
            <label>
              Method
              <select value={method} onChange={(e) => setMethod(e.target.value)}>
                <option>UPI</option><option>CARD</option><option>NETBANKING</option>
              </select>
            </label>
            <label>
              Provider token
              <select value={token} onChange={(e) => setToken(e.target.value)}>
                <option value="tok_demo_success">tok_demo_success (approve)</option>
                <option value="tok_fail_demo">tok_fail_demo (decline)</option>
              </select>
            </label>
            <div className="full">
              <ErrorText error={error} />
              <button disabled={busy}>Pay now</button> <button type="button" className="secondary" onClick={() => setPaying(null)}>Cancel</button>
            </div>
          </form>
        )}
      </Panel>
      <Panel title="My quotes">
        {quotes.data.length === 0 && <Empty>No quotes yet.</Empty>}
        <table>
          <thead><tr><th>Created</th><th>Product</th><th>Sum insured</th><th>Premium</th><th>Status</th><th>Valid until</th></tr></thead>
          <tbody>
            {quotes.data.map((q) => (
              <tr key={q.id}>
                <td>{formatDate(q.created_at)}</td><td>{CATALOG[q.product_code].short}</td><td>{inrWords(Number(q.sum_insured))}</td>
                <td>{formatINR(q.total_premium)}</td><td><Status value={q.status} /></td><td>{formatDate(q.valid_until)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>
    </>
  );
}

export function DocumentsPanel() {
  const load = useCallback(() => api.get<DocumentSummary[]>('/documents'), []);
  const { data, error, reload } = useLoad(load, []);
  const [open, setOpen] = useState<DocumentFull | null>(null);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const action = useAction();

  async function ask(e: FormEvent) {
    e.preventDefault();
    const r = await action.run(() => api.post<{ results: SearchResult[] }>('/rag/search', { query, top_k: 5 }));
    if (r) setResults(r.results);
  }

  return (
    <>
      <Panel title="Search documents">
        <form className="row" onSubmit={ask}>
          <input placeholder="Search words in your documents, e.g. nominee or premium" value={query}
            onChange={(e) => setQuery(e.target.value)} minLength={3} required />
          <button disabled={action.busy}>Search</button>
        </form>
        <ErrorText error={action.error} />
        {results && results.length === 0 && <Empty>No matching passages.</Empty>}
        {results?.map((r) => (
          <article key={r.chunk_id} className="hit">
            <small>{r.title}, {r.section}</small>
            <p>{r.text.split('\n').slice(1).join(' ')}</p>
          </article>
        ))}
      </Panel>
      <Panel title="Documents" actions={<button className="secondary" onClick={() => void reload()}>Refresh</button>}>
        <ErrorText error={error} />
        <table>
          <thead><tr><th>Title</th><th>Type</th><th>Version</th><th>Created</th><th /></tr></thead>
          <tbody>
            {data.map((d) => (
              <tr key={d.id}>
                <td>{d.title}</td><td>{d.doc_type.replaceAll('_', ' ')}</td><td>v{d.version}</td><td>{formatDate(d.created_at)}</td>
                <td><button className="secondary" onClick={async () => setOpen(await api.get<DocumentFull>(`/documents/${d.id}`))}>Open</button></td>
              </tr>
            ))}
          </tbody>
        </table>
        {open && (
          <div className="doc">
            <button className="text-button close" onClick={() => setOpen(null)}>Close</button>
            <Markdown source={open.content_markdown} />
          </div>
        )}
      </Panel>
    </>
  );
}
