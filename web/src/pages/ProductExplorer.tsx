import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { api, ApiError } from '../api';
import { amountToSlider, CATALOG, inrWords, sliderToAmount } from '../catalog';
import { Cross, ProductIcon, Tick } from '../components/Icons';
import { ErrorText } from '../components/Panel';
import { formatDate, formatINR, formatRupees } from '../format';
import { useAction, useLoad } from '../hooks';
import type { Breakdown, ClaimTypeRequirement, Customer, Policy, Product, ProductCode, Quote } from '../types';

interface Calculation {
  total_premium: string;
  breakdown: Breakdown;
}

const OCCUPATION = { LOW: 'office / desk work', MEDIUM: 'field work', HIGH: 'hazardous work' } as const;

/** Customer: compare products, read what each covers, see a live price, then quote and apply. */
export function ProductExplorer({ onApplied, onGoToKyc, onGoToProfile }: {
  onApplied: () => void; onGoToKyc: () => void; onGoToProfile: () => void;
}) {
  const loadProducts = useCallback(() => api.get<Product[]>('/premium/products'), []);
  const loadProfile = useCallback(async () => {
    try {
      return await api.get<Customer>('/customers/me');
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }
  }, []);
  const loadClaims = useCallback(() => api.get<ClaimTypeRequirement[]>('/claims/requirements').catch(() => []), []);
  const products = useLoad(loadProducts, []);
  const profile = useLoad<Customer | null>(loadProfile, null);
  const claimTypes = useLoad(loadClaims, [] as ClaimTypeRequirement[]);
  const [selected, setSelected] = useState<ProductCode>('HEALTH');
  const product = products.data.find((p) => p.product_code === selected);
  const fromPrices = useFromPrices(products.data, profile.data);

  return (
    <div className="explorer">
      <header className="explorer-head">
        <h1>Choose your cover</h1>
        <p>Pick a plan to see exactly what it covers, what it doesn't, and your price as you adjust it.</p>
      </header>

      <div className="product-cards" role="radiogroup" aria-label="Insurance plans">
        {products.data.map((p) => {
          const info = CATALOG[p.product_code];
          const on = p.product_code === selected;
          return (
            <button key={p.product_code} role="radio" aria-checked={on} className={`product-card${on ? ' on' : ''}`}
              style={{ ['--accent' as string]: info.accent }} onClick={() => setSelected(p.product_code)}>
              <span className="product-icon"><ProductIcon code={p.product_code} /></span>
              <span className="product-name">{p.name}</span>
              <span className="product-tagline">{info.tagline}</span>
              <span className="product-from">
                {fromPrices[p.product_code] ? <>from <strong>{formatRupees(fromPrices[p.product_code])}</strong> a year</> : `${inrWords(Number(p.min_sum_insured))} – ${inrWords(Number(p.max_sum_insured))} cover`}
              </span>
            </button>
          );
        })}
      </div>
      <ErrorText error={products.error} />

      {product && (
        <ProductDetails key={product.product_code} product={product} profile={profile.data}
          claimTypes={claimTypes.data.filter((c) => c.product_code === product.product_code)}
          onApplied={onApplied} onGoToKyc={onGoToKyc} onGoToProfile={onGoToProfile} />
      )}
    </div>
  );
}

/** "from ₹X a year": the price of the smallest cover for this customer's profile. */
function useFromPrices(products: Product[], profile: Customer | null): Partial<Record<ProductCode, string>> {
  const [prices, setPrices] = useState<Partial<Record<ProductCode, string>>>({});
  useEffect(() => {
    if (!profile || products.length === 0) return;
    let live = true;
    void Promise.all(products.map(async (p) => {
      try {
        const c = await api.post<Calculation>('/premium/calculate', {
          product_code: p.product_code, sum_insured: Number(p.min_sum_insured), term_years: p.min_term_years,
          age: profile.age, smoker: profile.smoker, occupation_class: profile.occupation_class,
        });
        return [p.product_code, c.total_premium] as const;
      } catch {
        return [p.product_code, undefined] as const;
      }
    })).then((rows) => { if (live) setPrices(Object.fromEntries(rows.filter(([, v]) => v))); });
    return () => { live = false; };
  }, [products, profile]);
  return prices;
}

function ProductDetails({ product, profile, claimTypes, onApplied, onGoToKyc, onGoToProfile }: {
  product: Product; profile: Customer | null; claimTypes: ClaimTypeRequirement[];
  onApplied: () => void; onGoToKyc: () => void; onGoToProfile: () => void;
}) {
  const info = CATALOG[product.product_code];
  const min = Number(product.min_sum_insured);
  const max = Number(product.max_sum_insured);
  const [cover, setCover] = useState(() => Math.min(max, Math.max(min, info.coverPresets[0])));
  const [term, setTerm] = useState(product.min_term_years);
  const eligible = !profile || (profile.age >= product.min_age && profile.age <= product.max_age);

  return (
    <section className="product-details" style={{ ['--accent' as string]: info.accent }} aria-label={`${product.name} details`}>
      <div className="details-main">
        <p className="for-whom"><strong>Who it's for.</strong> {info.forWhom}</p>

        <div className="cover-lists">
          <div>
            <h3>What's covered</h3>
            <ul className="covered">
              {info.covered.map((c) => (
                <li key={c.title}><span className="icon-ok"><Tick /></span><div><strong>{c.title}</strong><span>{c.detail}</span></div></li>
              ))}
            </ul>
          </div>
          <div>
            <h3>Not covered</h3>
            <ul className="not-covered">
              {info.notCovered.map((c) => <li key={c}><span className="icon-no"><Cross /></span><span>{c}</span></li>)}
            </ul>
          </div>
        </div>

        <h3>Good to know</h3>
        <dl className="good-to-know">
          {info.goodToKnow.map((g) => <div key={g.title}><dt>{g.title}</dt><dd>{g.detail}</dd></div>)}
        </dl>

        <h3>Plan limits</h3>
        <dl className="limits">
          <div><dt>Cover</dt><dd>{inrWords(min)} – {inrWords(max)}</dd></div>
          <div><dt>Policy term</dt><dd>{product.min_term_years === product.max_term_years ? `${product.min_term_years} year` : `${product.min_term_years} – ${product.max_term_years} years`}</dd></div>
          <div><dt>Age to apply</dt><dd>{product.min_age} – {product.max_age}</dd></div>
          <div><dt>Payment</dt><dd>Yearly, online</dd></div>
        </dl>

        {claimTypes.length > 0 && (
          <>
            <h3>If you need to claim</h3>
            <div className="claim-types">
              {claimTypes.map((t) => (
                <div key={t.claim_type} className="claim-type">
                  <strong>{t.label}</strong>
                  <ol>
                    {t.documents.filter((d) => d.required).map((d) => <li key={d.doc_type}>{d.label}</li>)}
                  </ol>
                </div>
              ))}
            </div>
            <p className="hint">File online and upload these documents; AI checks them within minutes and a claims officer approves.</p>
          </>
        )}
        <p className="hint">This is a summary. The policy wording sets out the full terms and conditions.</p>
      </div>

      <aside className="estimator" aria-label="Your price">
        {!profile ? (
          <div className="estimator-empty">
            <h3>See your price</h3>
            <p>Your price depends on your age, smoking and work. Save your profile to see it here.</p>
            <button onClick={onGoToProfile}>Complete your profile</button>
          </div>
        ) : !eligible ? (
          <div className="estimator-empty">
            <h3>Not available at your age</h3>
            <p>This plan is for ages {product.min_age} to {product.max_age}. You are {profile.age}.</p>
          </div>
        ) : (
          <Estimator product={product} profile={profile} cover={cover} setCover={setCover} term={term} setTerm={setTerm}
            presets={info.coverPresets.filter((p) => p >= min && p <= max)} onApplied={onApplied} onGoToKyc={onGoToKyc} />
        )}
      </aside>
    </section>
  );
}

function Estimator({ product, profile, cover, setCover, term, setTerm, presets, onApplied, onGoToKyc }: {
  product: Product; profile: Customer; cover: number; setCover: (n: number) => void; term: number;
  setTerm: (n: number) => void; presets: number[]; onApplied: () => void; onGoToKyc: () => void;
}) {
  const min = Number(product.min_sum_insured);
  const max = Number(product.max_sum_insured);
  const [calc, setCalc] = useState<Calculation | null>(null);
  const [pricing, setPricing] = useState(false);
  const [quote, setQuote] = useState<Quote | null>(null);
  const quoting = useAction();

  // live price: recalculated 350 ms after the customer stops moving a slider
  useEffect(() => {
    let live = true;
    setPricing(true);
    const timer = setTimeout(() => {
      api.post<Calculation>('/premium/calculate', {
        product_code: product.product_code, sum_insured: cover, term_years: term, age: profile.age,
        smoker: profile.smoker, occupation_class: profile.occupation_class,
      }).then((c) => { if (live) { setCalc(c); setPricing(false); } })
        .catch(() => { if (live) setPricing(false); });
    }, 350);
    return () => { live = false; clearTimeout(timer); };
  }, [product.product_code, cover, term, profile]);

  const total = calc ? Number(calc.total_premium) : 0;
  const shown = useTween(total);
  const b = calc?.breakdown;

  async function getQuote() {
    const q = await quoting.run(() => api.post<Quote>('/quotes', { product_code: product.product_code, sum_insured: cover, term_years: term }));
    if (q) setQuote(q);
  }

  if (quote) return <ApplyForm quote={quote} product={product} onBack={() => setQuote(null)} onApplied={onApplied} onGoToKyc={onGoToKyc} />;

  return (
    <div className="estimate">
      <div className="price" aria-live="polite">
        <span className="price-label">Your yearly premium</span>
        <strong className={`price-figure${pricing ? ' pricing' : ''}`}>{calc ? formatRupees(shown) : '…'}</strong>
        {calc && <span className="price-sub">about {formatRupees(total / 12)} a month, for {inrWords(cover)} of cover</span>}
      </div>

      <label className="slider">
        <span className="slider-head"><span>Cover</span><strong>{inrWords(cover)}</strong></span>
        <input type="range" min={0} max={100} value={amountToSlider(cover, min, max)}
          onChange={(e) => setCover(sliderToAmount(Number(e.target.value), min, max))} aria-valuetext={inrWords(cover)} />
        <span className="slider-ends"><span>{inrWords(min)}</span><span>{inrWords(max)}</span></span>
      </label>
      {presets.length > 0 && (
        <div className="presets" role="group" aria-label="Common cover amounts">
          {presets.map((p) => <button key={p} type="button" className={p === cover ? 'on' : ''} onClick={() => setCover(p)}>{inrWords(p)}</button>)}
        </div>
      )}

      {product.max_term_years > product.min_term_years && (
        <label className="slider">
          <span className="slider-head"><span>Policy term</span><strong>{term} {term === 1 ? 'year' : 'years'}</strong></span>
          <input type="range" min={product.min_term_years} max={product.max_term_years} value={term}
            onChange={(e) => setTerm(Number(e.target.value))} />
          <span className="slider-ends"><span>{product.min_term_years}</span><span>{product.max_term_years} years</span></span>
        </label>
      )}

      {b && (
        <dl className="breakdown">
          <div><dt>Base rate for {inrWords(cover)}</dt><dd>{formatINR(b.base_premium)}</dd></div>
          <div><dt>Age {profile.age}</dt><dd>× {b.age_factor}</dd></div>
          <div><dt>{profile.smoker ? 'Smoker, ' : 'Non-smoker, '}{OCCUPATION[profile.occupation_class as keyof typeof OCCUPATION]}</dt><dd>× {b.risk_multiplier}</dd></div>
          {b.min_premium_applied && <div><dt>Minimum premium applies</dt><dd>{formatINR(b.net_premium)}</dd></div>}
          {Number(b.gst) > 0 && <div><dt>GST {Math.round(Number(b.gst_rate) * 100)}%</dt><dd>{formatINR(b.gst)}</dd></div>}
        </dl>
      )}

      <ErrorText error={quoting.error} />
      <button className="cta" disabled={!calc || quoting.busy} onClick={() => void getQuote()}>
        {quoting.busy ? 'Saving your quote…' : 'Get this quote'}
      </button>
      <p className="hint">A quote is valid for 30 days. Your price is fixed when you apply.</p>
    </div>
  );
}

function ApplyForm({ quote, product, onBack, onApplied, onGoToKyc }: {
  quote: Quote; product: Product; onBack: () => void; onApplied: () => void; onGoToKyc: () => void;
}) {
  const [nominee, setNominee] = useState('');
  const [relationship, setRelationship] = useState('SPOUSE');
  const [declared, setDeclared] = useState(false);
  const loadKyc = useCallback(async () => (await api.get<Customer>('/customers/me')).kyc_status ?? 'NOT_STARTED', []);
  const { data: kyc } = useLoad<string>(loadKyc, 'VERIFIED');
  const { error, busy, run } = useAction();

  async function apply(e: FormEvent) {
    e.preventDefault();
    const p = await run(() => api.post<Policy>('/policies', {
      quote_id: quote.id, nominee_name: nominee, nominee_relationship: relationship, declarations_accepted: declared,
    }));
    if (p) onApplied();
  }

  return (
    <div className="estimate">
      <div className="price">
        <span className="price-label">Your quote for {product.name}</span>
        <strong className="price-figure">{formatRupees(quote.total_premium)}</strong>
        <span className="price-sub">a year for {inrWords(Number(quote.sum_insured))} cover, {quote.term_years} {quote.term_years === 1 ? 'year' : 'years'}. Valid until {formatDate(quote.valid_until)}.</span>
      </div>
      {kyc !== 'VERIFIED' && (
        <p className="callout">
          Complete KYC before applying: upload your PAN card and one ID proof.{' '}
          <button type="button" className="text-button" onClick={onGoToKyc}>Go to KYC</button>
        </p>
      )}
      <form className="apply-form" onSubmit={apply}>
        <label>Nominee name<input value={nominee} onChange={(e) => setNominee(e.target.value)} required minLength={2} /></label>
        <label>Relationship
          <select value={relationship} onChange={(e) => setRelationship(e.target.value)}>
            {['SPOUSE', 'CHILD', 'PARENT', 'SIBLING', 'OTHER'].map((r) => <option key={r} value={r}>{r.charAt(0) + r.slice(1).toLowerCase()}</option>)}
          </select>
        </label>
        <label className="check">
          <input type="checkbox" checked={declared} onChange={(e) => setDeclared(e.target.checked)} />
          The information in my profile is true and complete.
        </label>
        <ErrorText error={error} />
        <button className="cta" disabled={busy || !declared || kyc !== 'VERIFIED'}>Apply for this policy</button>
        <button type="button" className="text-button" onClick={onBack}>Change cover</button>
      </form>
      <p className="hint">An underwriter reviews your application, usually within a working day. You pay once it is approved.</p>
    </div>
  );
}

/** Animates a number towards its new value (skipped when the user prefers reduced motion). */
function useTween(target: number, ms = 320): number {
  const [value, setValue] = useState(target);
  const from = useRef(target);
  const reduced = useMemo(() => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches, []);
  useEffect(() => {
    if (reduced || from.current === 0) {
      from.current = target;
      setValue(target);
      return;
    }
    const start = performance.now();
    const begin = from.current;
    let frame = 0;
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / ms);
      const eased = 1 - (1 - t) ** 3;
      setValue(begin + (target - begin) * eased);
      if (t < 1) frame = requestAnimationFrame(step);
      else from.current = target;
    };
    frame = requestAnimationFrame(step);
    return () => { cancelAnimationFrame(frame); from.current = target; };
  }, [target, ms, reduced]);
  return value;
}
