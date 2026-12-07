import type { ProductCode } from '../types';

/** Simple line icons, drawn for this app (24px grid, currentColor). */
export function ProductIcon({ code, size = 28 }: { code: ProductCode; size?: number }) {
  const common = { width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.6,
    strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true };
  if (code === 'TERM_LIFE') {
    return (
      <svg {...common}>
        <path d="M12 21s-7-4.4-7-10.2A4 4 0 0 1 12 8a4 4 0 0 1 7 2.8C19 16.6 12 21 12 21Z" />
        <path d="M9 13.5h6M12 10.5v6" />
      </svg>
    );
  }
  if (code === 'HEALTH') {
    return (
      <svg {...common}>
        <rect x="3.5" y="5" width="17" height="14" rx="2.5" />
        <path d="M12 8.5v7M8.5 12h7" />
      </svg>
    );
  }
  return (
    <svg {...common}>
      <path d="M4 15.5V12l2-4.5A2 2 0 0 1 7.8 6.3h8.4A2 2 0 0 1 18 7.5l2 4.5v3.5" />
      <path d="M3 15.5h18v2.5H3z" />
      <circle cx="7.5" cy="18" r="1.6" />
      <circle cx="16.5" cy="18" r="1.6" />
      <path d="M6 12h12" />
    </svg>
  );
}

export function Tick() {
  return <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8.5l3 3 6-7" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>;
}

export function Cross() {
  return <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M4.5 4.5l7 7M11.5 4.5l-7 7" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /></svg>;
}
