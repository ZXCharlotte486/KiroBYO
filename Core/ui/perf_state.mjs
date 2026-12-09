// Source of truth for ui/perf_state.mjs. Same in-memory-only snapshot semantics.
// A remount paints the previous view immediately while /status refreshes.
// This cache is not an authorization authority and is never browser-persisted.
const REENTRY_MS = 60 * 60 * 1000;
let snapshot = null;
let capturedAt = 0;
export function rememberStatus(status, now = Date.now()) {
    if (!status || typeof status !== 'object')
        return;
    snapshot = status;
    capturedAt = now;
}
export function recentStatus(now = Date.now()) {
    return snapshot && now >= capturedAt && now - capturedAt <= REENTRY_MS ? snapshot : null;
}
export function clearStatusSnapshot() { snapshot = null; capturedAt = 0; }
export const PREFERENCE_PATHS = Object.freeze({
    ui_language: '/preferences/ui-language',
    response_language: '/preferences/response-language',
    reasoning_language: '/preferences/reasoning-language',
});
export function preferenceValue(status, key) {
    if (!Object.hasOwn(PREFERENCE_PATHS, key))
        throw Error('unknown preference');
    return key === 'reasoning_language'
        ? status?.reasoning_language?.reasoning_language || 'auto'
        : status?.[key]?.value || 'auto';
}
export function patchPreference(status, key, value) {
    if (!status || !Object.hasOwn(PREFERENCE_PATHS, key))
        throw Error('unknown preference');
    const old = status[key] || {};
    return { ...status, [key]: key === 'reasoning_language'
            ? { ...old, reasoning_language: value }
            : { ...old, value } };
}
