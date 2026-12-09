// Source of truth for ui/perf_state.mjs. Same in-memory-only snapshot semantics.
// A remount paints the previous view immediately while /status refreshes.
// This cache is not an authorization authority and is never browser-persisted.
const REENTRY_MS = 60 * 60 * 1000;
type PreferenceRow = {value?: string; reasoning_language?: string; [key: string]: unknown};
export type PreferenceKey = 'ui_language' | 'response_language' | 'reasoning_language';
export type Status = Partial<Record<PreferenceKey, PreferenceRow | null>> & { [key: string]: unknown };
let snapshot: Status | null = null;
let capturedAt = 0;

export function rememberStatus(status: Status | null | undefined, now = Date.now()): void {
  if (!status || typeof status !== 'object') return;
  snapshot = status;
  capturedAt = now;
}
export function recentStatus(now = Date.now()): Status | null {
  return snapshot && now >= capturedAt && now - capturedAt <= REENTRY_MS ? snapshot : null;
}
export function clearStatusSnapshot(): void { snapshot = null; capturedAt = 0; }

export const PREFERENCE_PATHS = Object.freeze({
  ui_language: '/preferences/ui-language',
  response_language: '/preferences/response-language',
  reasoning_language: '/preferences/reasoning-language',
} as const);

export function preferenceValue(status: Status | null | undefined, key: PreferenceKey): string {
  if (!Object.hasOwn(PREFERENCE_PATHS, key)) throw Error('unknown preference');
  return key === 'reasoning_language'
    ? status?.reasoning_language?.reasoning_language || 'auto'
    : status?.[key]?.value || 'auto';
}

export function patchPreference(status: Status | null | undefined, key: PreferenceKey, value: string): Status {
  if (!status || !Object.hasOwn(PREFERENCE_PATHS, key)) throw Error('unknown preference');
  const old = status[key] || {};
  return {...status, [key]: key === 'reasoning_language'
    ? {...old, reasoning_language: value}
    : {...old, value}};
}
