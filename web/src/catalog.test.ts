import { describe, expect, it } from 'vitest';
import { amountToSlider, CATALOG, inrWords, sliderToAmount } from './catalog';
import { periodProgress } from './pages/CustomerHome';

describe('cover slider', () => {
  it('reaches both ends of the range and rounds to sensible amounts', () => {
    expect(sliderToAmount(0, 300000, 10000000)).toBe(300000);
    expect(sliderToAmount(100, 300000, 10000000)).toBe(10000000);
    const mid = sliderToAmount(50, 300000, 10000000);
    expect(mid).toBeGreaterThan(1000000);
    expect(mid % 100000).toBe(0);
  });
  it('round-trips an amount to roughly the same slider position', () => {
    expect(amountToSlider(sliderToAmount(37, 500000, 20000000), 500000, 20000000)).toBeCloseTo(37, -1);
    expect(amountToSlider(1, 500000, 20000000)).toBe(0);
  });
});

describe('inrWords', () => {
  it('uses lakh and crore', () => {
    expect(inrWords(500000)).toBe('₹5 lakh');
    expect(inrWords(2500000)).toBe('₹25 lakh');
    expect(inrWords(15000000)).toBe('₹1.5 crore');
    expect(inrWords(50000)).toBe('₹50,000');
  });
});

describe('catalog', () => {
  it('describes every product with cover and exclusions', () => {
    for (const info of Object.values(CATALOG)) {
      expect(info.covered.length).toBeGreaterThan(2);
      expect(info.notCovered.length).toBeGreaterThan(2);
      expect(info.coverPresets.length).toBeGreaterThan(0);
    }
  });
});

describe('periodProgress', () => {
  it('reports progress and days left', () => {
    const p = periodProgress('2026-01-01', '2026-12-31', new Date('2026-07-02'));
    expect(p?.pct).toBe(50);
    expect(p?.daysLeft).toBe(182);
    expect(periodProgress(null, null)).toBeNull();
  });
});
