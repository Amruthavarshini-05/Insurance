import { describe, expect, it } from 'vitest';
import { errorMessage, fileSize, formatDate, formatINR, formatRupees } from './format';

describe('formatINR (AC-WEB-01)', () => {
  it('uses Indian grouping', () => {
    expect(formatINR('1000000')).toBe('₹10,00,000.00');
    expect(formatINR(14750)).toBe('₹14,750.00');
  });
  it('handles empty values', () => {
    expect(formatINR(null)).toBe('—');
  });
});

describe('errorMessage (AC-WEB-02)', () => {
  it('passes strings through', () => {
    expect(errorMessage('Quote is EXPIRED')).toBe('Quote is EXPIRED');
  });
  it('flattens FastAPI validation errors', () => {
    expect(errorMessage([{ loc: ['body', 'phone'], msg: 'String should match pattern' }])).toBe('phone: String should match pattern');
  });
  it('flattens zod issues', () => {
    expect(errorMessage([{ path: ['subject'], message: 'Too short' }])).toBe('subject: Too short');
  });
});

it('formats dates', () => {
  expect(formatDate('2026-12-01T10:00:00Z')).toBe('2026-12-01');
});

describe('fileSize', () => {
  it('uses bytes, KB or MB', () => {
    expect(fileSize(222)).toBe('222 bytes');
    expect(fileSize(32 * 1024)).toBe('32 KB');
    expect(fileSize(3.5 * 1024 * 1024)).toBe('3.5 MB');
  });
});

describe('formatRupees', () => {
  it('shows whole rupees with Indian grouping', () => {
    expect(formatRupees('11250.00')).toBe('₹11,250');
    expect(formatRupees(1234567.6)).toBe('₹12,34,568');
    expect(formatRupees(null)).toBe('—');
  });
});
