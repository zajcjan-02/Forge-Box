# Stage 15 - Frontend Audit Display Missed Inline Sensitive Values

## Summary

The web app display sanitizer redacted ForgeBox token patterns and sensitive JSON keys, but it still allowed some inline sensitive strings to render verbatim in text fields.

## Impact

- Audit messages containing bearer-style strings could appear in the activity UI.
- Generic inline values such as `password=...`, `authorization: ...`, or session-like text could pass through to the browser.
- The backend and agent had already hardened their audit sanitizers in Stage 15D, so the gap was specifically in frontend rendering.

## Fix

- Hardened `apps/web/lib/safe-display.ts` to redact traceback-style strings, inline bearer-style strings, and inline sensitive key/value text.
- Added regression coverage in:
  - `apps/web/tests/safe-display.test.ts`
  - `apps/web/tests/json-block.test.tsx`
  - `apps/web/tests/activity-page.test.tsx`
  - `apps/web/tests/activity-detail-page.test.tsx`
