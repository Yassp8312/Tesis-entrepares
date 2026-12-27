import type { JsonValue } from '../../api/client.ts';
import { optional } from '../shared/loading.ts';
export interface MeasureDraft { kind: '' | 'warning' | 'ban'; note: string; days: string; context: string; codes: string[] }
export const emptyMeasure = (): MeasureDraft => ({ kind: '', note: '', days: '7', context: 'both', codes: [] });
export function measureProblems(draft: MeasureDraft, account: string) {
  const errors: Record<string, string> = {};
  if (draft.kind && !account) errors.measure = 'Indica primero la cuenta afectada.';
  if (draft.kind === 'ban' && !draft.codes.length) errors.codes = 'Elige al menos una acción.';
  return errors;
}
export function measureBody(draft: MeasureDraft, account: string, now = Date.now()): { [key: string]: JsonValue } {
  const base = { kind: draft.kind, account_id: account, note: optional(draft.note) };
  if (draft.kind !== 'ban') return base;
  const days = Number(draft.days);
  return { ...base, ends_at: days ? new Date(now + days * 86_400_000).toISOString() : null, restrictions: draft.codes.map(code => ({ capability_code: code, context_kind: draft.context })) };
}
