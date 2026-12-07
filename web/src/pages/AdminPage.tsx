import { useCallback, useState, type FormEvent } from 'react';
import { api, type Session } from '../api';
import { Empty, ErrorText, Panel, Status } from '../components/Panel';
import { formatDate, formatINR } from '../format';
import { useAction, useLoad } from '../hooks';
import type { EventRecord, Policy, PremiumRule, Summary } from '../types';
import { AssistantPanel } from './AssistantPanel';
import { ClaimsDesk } from './ClaimsDesk';
import { KycDesk } from './KycDesk';
import { DocumentsPanel } from './CustomerPage';
import { KnowledgePanel } from './KnowledgePanel';

type Tab = 'reviews' | 'claims' | 'kyc' | 'rules' | 'notify' | 'reports' | 'assistant' | 'knowledge' | 'documents' | 'users';

export function AdminPage({ session }: { session: Session }) {
  const isAdmin = session.role === 'ADMIN';
  const [tab, setTab] = useState<Tab>('reviews');
  const tabs: [Tab, string, boolean][] = [
    ['reviews', 'Underwriting queue', true],
    ['claims', 'Claims', true],
    ['kyc', 'KYC reviews', true],
    ['rules', 'Premium rules', true],
    ['notify', 'Send notification', isAdmin],
    ['reports', 'Reports', true],
    ['assistant', 'Ask Acme', true],
    ['knowledge', 'Knowledge base', isAdmin],
    ['documents', 'Documents', true],
    ['users', 'Staff users', isAdmin],
  ];
  return (
    <>
      <nav className="tabs">
        {tabs.filter(([, , visible]) => visible).map(([key, label]) => (
          <button key={key} className={tab === key ? 'active' : ''} onClick={() => setTab(key)}>{label}</button>
        ))}
      </nav>
      {tab === 'reviews' && <ReviewQueue />}
      {tab === 'claims' && <ClaimsDesk role={session.role} />}
      {tab === 'kyc' && <KycDesk />}
      {tab === 'rules' && <RulesPanel canEdit={isAdmin} />}
      {tab === 'notify' && isAdmin && <NotifyPanel />}
      {tab === 'reports' && <ReportsPanel showEvents={isAdmin} />}
      {tab === 'assistant' && <AssistantPanel session={session} />}
      {tab === 'knowledge' && isAdmin && <KnowledgePanel />}
      {tab === 'documents' && <DocumentsPanel />}
      {tab === 'users' && isAdmin && <UsersPanel />}
    </>
  );
}

function ReviewQueue() {
  const load = useCallback(() => api.get<Policy[]>('/admin/policies/pending'), []);
  const { data, error, reload } = useLoad(load, []);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const action = useAction();

  async function decide(id: string, decision: 'APPROVE' | 'REJECT') {
    const done = await action.run(() => api.post(`/admin/policies/${id}/review`, { decision, reason: reasons[id] || null }));
    if (done) await reload();
  }

  return (
    <Panel title="Policies waiting for review" actions={<button className="secondary" onClick={() => void reload()}>Refresh</button>}>
      <ErrorText error={error ?? action.error} />
      {data.length === 0 && <Empty>The queue is empty.</Empty>}
      <table>
        <thead>
          <tr><th>Policy</th><th>Customer</th><th>Product</th><th>Sum insured</th><th>Premium</th><th>Submitted</th><th>Decision</th></tr>
        </thead>
        <tbody>
          {data.map((p) => (
            <tr key={p.id}>
              <td>{p.policy_number}</td><td>{p.customer_name}</td><td>{p.product_code}</td>
              <td>{formatINR(p.sum_insured)}</td><td>{formatINR(p.annual_premium)}</td><td>{formatDate(p.submitted_at)}</td>
              <td className="decide">
                <input placeholder="Reason (required to reject)" value={reasons[p.id] ?? ''}
                  onChange={(e) => setReasons({ ...reasons, [p.id]: e.target.value })} />
                <button disabled={action.busy} onClick={() => void decide(p.id, 'APPROVE')}>Approve</button>
                <button disabled={action.busy} className="danger" onClick={() => void decide(p.id, 'REJECT')}>Reject</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}

const META_FIELDS = ['product_code', 'version', 'updated_by', 'updated_at'];

function RulesPanel({ canEdit }: { canEdit: boolean }) {
  const load = useCallback(() => api.get<PremiumRule[]>('/premium/rules'), []);
  const { data, error, reload } = useLoad(load, []);
  const [editing, setEditing] = useState<{ code: string; json: string } | null>(null);
  const action = useAction();

  function edit(rule: PremiumRule) {
    const input = Object.fromEntries(Object.entries(rule).filter(([k]) => !META_FIELDS.includes(k)));
    setEditing({ code: rule.product_code, json: JSON.stringify(input, null, 2) });
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!editing) return;
    let body: unknown;
    try {
      body = JSON.parse(editing.json);
    } catch {
      action.setError('The rule is not valid JSON');
      return;
    }
    const ok = await action.run(() => api.put(`/premium/rules/${editing.code}`, body));
    if (ok) {
      setEditing(null);
      await reload();
    }
  }

  return (
    <Panel title="Premium rules">
      <p className="hint">Every change creates a new rule version. Existing quotes keep the version they were priced with.</p>
      <ErrorText error={error} />
      <table>
        <thead><tr><th>Product</th><th>Version</th><th>Base rate /1000</th><th>Min premium</th><th>GST</th><th>Updated</th><th /></tr></thead>
        <tbody>
          {data.map((r) => (
            <tr key={r.product_code}>
              <td>{r.name}</td><td>v{r.version}</td><td>{String(r.base_rate_per_thousand)}</td>
              <td>{formatINR(String(r.min_premium))}</td><td>{Number(r.gst_rate) * 100}%</td>
              <td>{formatDate(r.updated_at)} by {r.updated_by}</td>
              <td>{canEdit && <button className="secondary" onClick={() => edit(r)}>Edit</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {editing && (
        <form onSubmit={save} className="stack">
          <h3>Edit {editing.code}</h3>
          <textarea rows={22} value={editing.json} onChange={(e) => setEditing({ ...editing, json: e.target.value })} spellCheck={false} />
          <ErrorText error={action.error} />
          <div><button disabled={action.busy}>Save new version</button> <button type="button" className="secondary" onClick={() => setEditing(null)}>Cancel</button></div>
        </form>
      )}
    </Panel>
  );
}

function NotifyPanel() {
  const [audience, setAudience] = useState<'ALL_CUSTOMERS' | 'USER'>('ALL_CUSTOMERS');
  const [recipient, setRecipient] = useState('');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [email, setEmail] = useState(true);
  const [sent, setSent] = useState<string | null>(null);
  const action = useAction();

  async function send(e: FormEvent) {
    e.preventDefault();
    setSent(null);
    const r = await action.run(() =>
      api.post<{ delivered_count: number }>('/admin/notifications', {
        audience, recipient_user_id: audience === 'USER' ? recipient : null, subject, body,
        channels: email ? ['IN_APP', 'EMAIL'] : ['IN_APP'],
      }),
    );
    if (r) setSent(`Delivered to ${r.delivered_count} recipient(s).`);
  }

  return (
    <Panel title="Send a notification">
      <form className="grid" onSubmit={send}>
        <label>
          Audience
          <select value={audience} onChange={(e) => setAudience(e.target.value as typeof audience)}>
            <option value="ALL_CUSTOMERS">All customers</option>
            <option value="USER">One customer (user id)</option>
          </select>
        </label>
        {audience === 'USER' && <label>Customer user id<input value={recipient} onChange={(e) => setRecipient(e.target.value)} required /></label>}
        <label className="full">Subject<input value={subject} onChange={(e) => setSubject(e.target.value)} required minLength={3} /></label>
        <label className="full">Message<textarea rows={5} value={body} onChange={(e) => setBody(e.target.value)} required minLength={3} /></label>
        <label className="check full"><input type="checkbox" checked={email} onChange={(e) => setEmail(e.target.checked)} /> Also send by email</label>
        <div className="full">
          <ErrorText error={action.error} />
          {sent && <p className="ok">{sent}</p>}
          <button disabled={action.busy}>Send</button>
        </div>
      </form>
    </Panel>
  );
}

function ReportsPanel({ showEvents }: { showEvents: boolean }) {
  const loadSummary = useCallback(() => api.get<Summary | null>('/admin/reports/summary'), []);
  const loadEvents = useCallback(
    () => (showEvents ? api.get<EventRecord[]>('/admin/events?limit=30') : Promise.resolve([] as EventRecord[])),
    [showEvents],
  );
  const summary = useLoad<Summary | null>(loadSummary, null);
  const events = useLoad(loadEvents, []);
  const s = summary.data;
  return (
    <>
      <Panel title="Business summary" actions={<button className="secondary" onClick={() => { void summary.reload(); void events.reload(); }}>Refresh</button>}>
        <ErrorText error={summary.error} />
        {s && (
          <>
            <div className="kpis">
              <Kpi label="Quotes" value={s.quotes_created} />
              <Kpi label="Applications" value={s.policies_submitted} />
              <Kpi label="Approved" value={s.policies_approved} />
              <Kpi label="Rejected" value={s.policies_rejected} />
              <Kpi label="Active policies" value={s.policies_active} />
              <Kpi label="Premium collected" value={formatINR(s.premium_collected)} />
              <Kpi label="Approval rate" value={s.approval_rate === null ? '—' : `${Math.round(s.approval_rate * 100)}%`} />
              <Kpi label="Failed payments" value={s.payments_failed} />
            </div>
            <table>
              <thead><tr><th>Product</th><th>Quotes</th><th>Applications</th><th>Active</th><th>Premium collected</th></tr></thead>
              <tbody>
                {Object.entries(s.by_product).map(([code, p]) => (
                  <tr key={code}><td>{code}</td><td>{p.quotes}</td><td>{p.policies_submitted}</td><td>{p.policies_active}</td><td>{formatINR(p.premium_collected)}</td></tr>
                ))}
              </tbody>
            </table>
            {s.claims && (
              <>
                <h3 className="section-title">Claims</h3>
                <div className="kpis">
                  <Kpi label="Claims submitted" value={s.claims.submitted} />
                  <Kpi label="Waiting for a decision" value={s.claims.awaiting_officer} />
                  <Kpi label="Waiting for the customer" value={s.claims.awaiting_customer} />
                  <Kpi label="Approved" value={s.claims.approved} />
                  <Kpi label="Rejected" value={s.claims.rejected} />
                  <Kpi label="Amount approved" value={formatINR(s.claims.amount_approved)} />
                </div>
              </>
            )}
          </>
        )}
      </Panel>
      {showEvents && (
        <Panel title="Recent domain events (audit view)">
          <table>
            <thead><tr><th>Time</th><th>Type</th><th>Producer</th></tr></thead>
            <tbody>
              {events.data.map((e) => (
                <tr key={e.event_id}><td>{e.occurred_at.replace('T', ' ').slice(0, 19)}</td><td><Status value={e.type} /></td><td>{e.producer}</td></tr>
              ))}
            </tbody>
          </table>
        </Panel>
      )}
    </>
  );
}

function Kpi({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="kpi">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function UsersPanel() {
  const [form, setForm] = useState({ email: '', full_name: '', password: '', role: 'UNDERWRITER' });
  const [created, setCreated] = useState<string | null>(null);
  const action = useAction();
  async function submit(e: FormEvent) {
    e.preventDefault();
    const u = await action.run(() => api.post<{ email: string; role: string }>('/auth/users', form));
    if (u) setCreated(`Created ${u.role.toLowerCase()} ${u.email}`);
  }
  return (
    <Panel title="Create a staff account">
      <form className="grid" onSubmit={submit}>
        <label>Full name<input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required /></label>
        <label>Email<input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required /></label>
        <label>Temporary password<input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required minLength={10} /></label>
        <label>
          Role
          <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
            <option value="UNDERWRITER">Underwriter</option>
            <option value="ADMIN">Admin</option>
          </select>
        </label>
        <div className="full">
          <ErrorText error={action.error} />
          {created && <p className="ok">{created}</p>}
          <button disabled={action.busy}>Create account</button>
        </div>
      </form>
    </Panel>
  );
}

export { Status };
