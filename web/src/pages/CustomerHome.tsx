import { useCallback } from 'react';
import { api, ApiError } from '../api';
import { CATALOG, inrWords } from '../catalog';
import { ProductIcon } from '../components/Icons';
import { Status } from '../components/Panel';
import { formatINR, formatRupees } from '../format';
import { useLoad } from '../hooks';
import type { ClaimSummary, Cover, Customer, Policy } from '../types';

export type Go = (tab: 'home' | 'plans' | 'policies' | 'claims' | 'kyc' | 'profile' | 'assistant') => void;

interface Overview {
  profile: Customer | null;
  policies: Policy[];
  claims: ClaimSummary[];
  covers: Record<string, Cover>;
}

async function loadOverview(): Promise<Overview> {
  let profile: Customer | null = null;
  try {
    profile = await api.get<Customer>('/customers/me');
  } catch (e) {
    if (!(e instanceof ApiError && e.status === 404)) throw e;
  }
  const [policies, claims] = await Promise.all([
    api.get<Policy[]>('/policies'),
    api.get<ClaimSummary[]>('/claims').catch(() => [] as ClaimSummary[]),
  ]);
  const active = policies.filter((p) => p.status === 'ACTIVE');
  const covers = Object.fromEntries(await Promise.all(active.map(async (p) => {
    try {
      return [p.id, await api.get<Cover>(`/claims/cover?policy_id=${encodeURIComponent(p.id)}`)] as const;
    } catch {
      return [p.id, null] as const;
    }
  })).then((rows) => rows.filter(([, c]) => c))) as Record<string, Cover>;
  return { profile, policies, claims, covers };
}

/** The customer's starting point: where they are in the journey, what needs them, and their cover. */
export function CustomerHome({ go }: { go: Go }) {
  const load = useCallback(loadOverview, []);
  const { data, loading } = useLoad<Overview>(load, { profile: null, policies: [], claims: [], covers: {} });
  const { profile, policies, claims, covers } = data;
  const first = profile?.full_name.split(' ')[0];

  const steps = [
    { key: 'profile', label: 'Profile', done: !!profile, go: () => go('profile') },
    { key: 'kyc', label: 'KYC', done: profile?.kyc_status === 'VERIFIED', go: () => go('kyc') },
    { key: 'apply', label: 'Choose a plan', done: policies.length > 0, go: () => go('plans') },
    { key: 'review', label: 'Approval', done: policies.some((p) => ['APPROVED', 'ACTIVE'].includes(p.status)), go: () => go('policies') },
    { key: 'pay', label: 'Payment', done: policies.some((p) => p.status === 'ACTIVE'), go: () => go('policies') },
  ];
  const current = steps.findIndex((s) => !s.done);

  const todo: { text: string; action: string; go: () => void; tone: 'warn' | 'info' }[] = [];
  if (!loading && !profile) todo.push({ text: 'Create your profile to see prices made for you.', action: 'Create profile', go: () => go('profile'), tone: 'info' });
  if (profile && profile.kyc_status === 'REJECTED') todo.push({ text: 'A KYC document wasn’t accepted. Upload it again to buy policies.', action: 'Fix KYC', go: () => go('kyc'), tone: 'warn' });
  if (profile && ['NOT_STARTED', undefined].includes(profile.kyc_status)) todo.push({ text: 'Complete KYC (PAN + one ID proof) before you apply.', action: 'Start KYC', go: () => go('kyc'), tone: 'info' });
  for (const p of policies.filter((x) => x.status === 'APPROVED')) {
    todo.push({ text: `${p.policy_number} is approved. Pay ${formatINR(p.annual_premium)} to start your cover.`, action: 'Pay now', go: () => go('policies'), tone: 'warn' });
  }
  for (const c of claims.filter((x) => x.status === 'ACTION_REQUIRED' || x.status === 'DRAFT')) {
    todo.push({ text: c.status === 'DRAFT' ? `Claim ${c.claim_number} isn’t submitted yet.` : `Claim ${c.claim_number} needs a document from you.`, action: 'Open claim', go: () => go('claims'), tone: 'warn' });
  }
  const active = policies.filter((p) => p.status === 'ACTIVE');
  const openClaims = claims.filter((c) => !['APPROVED', 'REJECTED'].includes(c.status));

  return (
    <div className="home">
      <section className="home-hero">
        <div>
          <h1>{first ? `Hello, ${first}` : 'Welcome to Acme Insurance'}</h1>
          <p>{active.length > 0
            ? `You have ${active.length} active ${active.length === 1 ? 'policy' : 'policies'} protecting ${inrWords(active.reduce((s, p) => s + Number(p.sum_insured), 0))}.`
            : 'Life, health and motor cover you can read, price and buy in minutes.'}</p>
        </div>
        <div className="hero-actions">
          <button className="cta" onClick={() => go('plans')}>Explore plans</button>
          {active.length > 0 && <button className="secondary" onClick={() => go('claims')}>Make a claim</button>}
        </div>
      </section>

      {active.length === 0 && (
        <ol className="journey" aria-label="Steps to get covered">
          {steps.map((s, i) => (
            <li key={s.key} className={s.done ? 'done' : i === current ? 'current' : ''}>
              <button type="button" onClick={s.go}>
                <span className="journey-dot">{s.done ? '✓' : i + 1}</span>
                <span className="journey-label">{s.label}</span>
              </button>
            </li>
          ))}
        </ol>
      )}

      {todo.length > 0 && (
        <section className="todo" aria-label="Needs your attention">
          <h2>Needs your attention</h2>
          <ul>
            {todo.map((t) => (
              <li key={t.text} className={`todo-${t.tone}`}>
                <span>{t.text}</span>
                <button className="secondary" onClick={t.go}>{t.action}</button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {active.length > 0 && (
        <section aria-label="Your cover">
          <h2 className="home-h2">Your cover</h2>
          <div className="policy-grid">
            {active.map((p) => <PolicyCard key={p.id} policy={p} cover={covers[p.id]} />)}
          </div>
        </section>
      )}

      {openClaims.length > 0 && (
        <section className="claims-strip" aria-label="Claims in progress">
          <h2 className="home-h2">Claims in progress</h2>
          <ul>
            {openClaims.map((c) => (
              <li key={c.id}>
                <span><strong>{c.claim_number}</strong> {formatINR(c.claimed_amount)}</span>
                <Status value={c.status} />
                <button className="text-button" onClick={() => go('claims')}>View</button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="home-help">
        <div>
          <h2 className="home-h2">Questions about your cover?</h2>
          <p>Ask Acme answers from your own policy documents and shows where each answer comes from.</p>
        </div>
        <button className="secondary" onClick={() => go('assistant')}>Ask a question</button>
      </section>
    </div>
  );
}

/** A policy as a card: product colour, period progress and cover left. */
export function PolicyCard({ policy: p, cover, children }: { policy: Policy; cover?: Cover; children?: React.ReactNode }) {
  const info = CATALOG[p.product_code];
  const sum = Number(p.sum_insured);
  const left = cover ? Number(cover.available_cover) : sum;
  const leftPct = sum > 0 ? Math.round((left / sum) * 100) : 0;
  const period = periodProgress(p.start_date, p.end_date);
  return (
    <article className="policy-card" style={{ ['--accent' as string]: info.accent }}>
      <header>
        <span className="product-icon"><ProductIcon code={p.product_code} size={22} /></span>
        <div>
          <strong>{info.short} cover</strong>
          <small>{p.policy_number}</small>
        </div>
        <Status value={p.status} />
      </header>
      <div className="policy-sum">
        <span>{inrWords(sum)}</span>
        <small>{formatRupees(p.annual_premium)} a year</small>
      </div>
      {p.status === 'ACTIVE' && (
        <>
          <div className="meter" aria-label={`Cover left ${leftPct}%`}>
            <div className="meter-head"><span>Cover left</span><strong>{inrWords(left)}</strong></div>
            <div className="meter-bar"><span style={{ width: `${leftPct}%` }} /></div>
          </div>
          {period && (
            <div className="meter subtle" aria-label={`${period.daysLeft} days left in this policy period`}>
              <div className="meter-head"><span>{p.start_date} → {p.end_date}</span><strong>{period.daysLeft > 730 ? `${Math.round(period.daysLeft / 365)} years left` : `${period.daysLeft} days left`}</strong></div>
              <div className="meter-bar"><span style={{ width: `${period.pct}%` }} /></div>
            </div>
          )}
        </>
      )}
      {p.status === 'PENDING_REVIEW' && <p className="policy-note">An underwriter is reviewing your application.</p>}
      {p.status === 'APPROVED' && <p className="policy-note">Approved. Pay the first premium to start your cover.</p>}
      {p.status === 'REJECTED' && <p className="policy-note">Not approved{p.decision_reason ? `: ${p.decision_reason}` : '.'}</p>}
      <footer><small>Nominee: {p.nominee_name}</small>{children}</footer>
    </article>
  );
}

export function periodProgress(start: string | null, end: string | null, today = new Date()) {
  if (!start || !end) return null;
  const s = new Date(start).getTime();
  const e = new Date(end).getTime();
  const total = Math.max(e - s, 1);
  const done = Math.min(Math.max(today.getTime() - s, 0), total);
  return { pct: Math.round((done / total) * 100), daysLeft: Math.max(0, Math.ceil((e - today.getTime()) / 86400000)) };
}
