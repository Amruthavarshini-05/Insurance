/** AC-WEB-01: Indian number grouping, 2 decimals. */
export function formatINR(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') return '—';
  const n = typeof value === 'number' ? value : Number(value);
  if (Number.isNaN(n)) return String(value);
  return `₹${n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

/** Whole rupees for headline figures: ₹11,250 */
export function formatRupees(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') return '—';
  const n = Math.round(Number(value));
  return Number.isNaN(n) ? String(value) : `₹${n.toLocaleString('en-IN')}`;
}

export function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} bytes`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function formatDate(value: string | null | undefined): string {
  return value ? value.slice(0, 10) : '—';
}

/** AC-WEB-02: FastAPI returns `detail` as a string or a list of validation errors. */
export function errorMessage(detail: unknown): string {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => {
        if (d && typeof d === 'object') {
          const item = d as { loc?: unknown[]; path?: unknown[]; msg?: string; message?: string };
          const where = (item.loc ?? item.path ?? []).filter((p) => p !== 'body').join('.');
          return `${where ? `${where}: ` : ''}${item.msg ?? item.message ?? 'invalid'}`;
        }
        return String(d);
      })
      .join('; ');
  }
  return 'Request failed';
}
