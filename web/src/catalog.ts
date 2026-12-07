/** Product information shown to customers before they buy.
 *  Limits, ages and terms come live from premium-service (/premium/products); claim documents come live from
 *  claims-service (/claims/requirements). This file holds the descriptive content only.
 *  It is a summary: the policy wording decides. Business owners: edit the text here (spec: specs/web/ui-spec.md). */
import type { ProductCode } from './types';

export interface ProductInfo {
  code: ProductCode;
  short: string;
  tagline: string;
  forWhom: string;
  accent: string; // CSS colour token name for the product's accent
  covered: { title: string; detail: string }[];
  notCovered: string[];
  goodToKnow: { title: string; detail: string }[];
  coverPresets: number[]; // quick picks for the sum insured
}

export const CATALOG: Record<ProductCode, ProductInfo> = {
  TERM_LIFE: {
    code: 'TERM_LIFE',
    short: 'Term Life',
    tagline: 'A lump sum for your family if you are not there',
    forWhom: 'Earning members with people who depend on their income: a spouse, children, parents, or a home loan.',
    accent: 'var(--life)',
    covered: [
      { title: 'Death from any cause', detail: 'Illness, accident or natural causes, after the first-year exclusions below.' },
      { title: 'Full sum insured to your nominee', detail: 'Paid as one lump sum to the nominee you name when you apply.' },
      { title: 'Fixed premium', detail: 'The premium you are quoted stays the same every year of the term.' },
      { title: 'Worldwide cover', detail: 'You are covered wherever you live or travel.' },
    ],
    notCovered: [
      'Suicide within 12 months of the start date (premiums paid are refunded as the wording sets out)',
      'Death while taking part in a criminal act',
      'Non-disclosure of a health condition or smoking at application',
      'Hazardous sports or occupations not declared in your profile',
    ],
    goodToKnow: [
      { title: 'No maturity payout', detail: 'Pure protection: if you outlive the term, nothing is paid. That is what keeps the premium low.' },
      { title: 'Smoking matters', detail: 'Smokers pay about 50% more. Declare it truthfully: undisclosed smoking can void a claim.' },
      { title: 'How to size it', detail: 'A common rule of thumb is 10–15 times your yearly income plus any loans.' },
    ],
    coverPresets: [2500000, 5000000, 10000000],
  },
  HEALTH: {
    code: 'HEALTH',
    short: 'Health',
    tagline: 'Hospital bills paid back, so savings stay saved',
    forWhom: 'Anyone aged 18–75 who wants their own cover, separate from or on top of an employer plan.',
    accent: 'var(--health)',
    covered: [
      { title: 'Hospitalisation', detail: 'Room, nursing, ICU, surgeon and doctor fees, medicines and tests during a stay of 24 hours or more.' },
      { title: 'Before and after a stay', detail: 'Related medical expenses 30 days before admission and 60 days after discharge.' },
      { title: 'Day-care procedures', detail: 'Treatments that need less than 24 hours in hospital, such as cataract surgery or dialysis.' },
      { title: 'Ambulance', detail: 'Road ambulance to the hospital in an emergency.' },
    ],
    notCovered: [
      'Any illness in the first 30 days (accidents are covered from day one)',
      'Pre-existing conditions during the first 36 months',
      'Cosmetic or weight-loss treatment, unless needed after an accident',
      'Outpatient consultations without a hospital stay',
    ],
    goodToKnow: [
      { title: 'Reimbursement claims', detail: 'Pay the hospital, then claim online with the discharge summary, final bill and payment receipt. AI checks the documents in minutes; a claims officer approves.' },
      { title: 'Cover resets yearly', detail: 'The sum insured is available each policy year; approved claims reduce what is left for that year.' },
      { title: 'Age is priced in bands', detail: 'The premium steps up at 36, 46, 56 and 66.' },
    ],
    coverPresets: [500000, 1000000, 2500000],
  },
  MOTOR: {
    code: 'MOTOR',
    short: 'Motor',
    tagline: 'Your car repaired or replaced, not your savings',
    forWhom: 'Owners of a private car registered in India. Sum insured is the car’s insured declared value (IDV).',
    accent: 'var(--motor)',
    covered: [
      { title: 'Accident damage', detail: 'Repairs to your car after a collision, overturning or fall.' },
      { title: 'Theft', detail: 'The insured value if the car is stolen and not traced by the police.' },
      { title: 'Fire, flood and natural disasters', detail: 'Damage from fire, explosion, storm, flood, earthquake or landslide.' },
      { title: 'Third-party liability', detail: 'Injury to other people and damage to their property, as required by law.' },
    ],
    notCovered: [
      'Driving without a valid licence, or under the influence of alcohol or drugs',
      'Normal wear and tear, mechanical or electrical breakdown',
      'Using the car commercially (taxi, delivery) on a private policy',
      'Damage outside India',
    ],
    goodToKnow: [
      { title: 'Claims need the paperwork', detail: 'Accident: repair estimate, driving licence and RC. Theft: FIR, RC and the police final report.' },
      { title: 'GST applies', detail: 'Motor premiums carry 18% GST; it is shown separately in your quote.' },
      { title: 'Young drivers', detail: 'Owners aged 18–25 pay a higher rate.' },
    ],
    coverPresets: [300000, 600000, 1000000],
  },
};

/** Slider positions map to rounded rupee amounts on a log scale, so ₹50,000 and ₹2 crore are both reachable. */
export function sliderToAmount(position: number, min: number, max: number, steps = 100): number {
  const t = Math.min(Math.max(position, 0), steps) / steps;
  const raw = Math.exp(Math.log(min) + t * (Math.log(max) - Math.log(min)));
  return Math.min(max, Math.max(min, roundNice(raw)));
}

export function amountToSlider(amount: number, min: number, max: number, steps = 100): number {
  const a = Math.min(Math.max(amount, min), max);
  return Math.round(((Math.log(a) - Math.log(min)) / (Math.log(max) - Math.log(min))) * steps);
}

function roundNice(n: number): number {
  const step = n >= 10000000 ? 500000 : n >= 1000000 ? 100000 : n >= 100000 ? 25000 : 5000;
  return Math.round(n / step) * step;
}

/** ₹12,34,567 → "₹12.3 lakh"; ₹1,50,00,000 → "₹1.5 crore" */
export function inrWords(n: number): string {
  if (n >= 10000000) return `₹${trim(n / 10000000)} crore`;
  if (n >= 100000) return `₹${trim(n / 100000)} lakh`;
  return `₹${Math.round(n).toLocaleString('en-IN')}`;
}

function trim(x: number): string {
  return (Math.round(x * 10) / 10).toString();
}
