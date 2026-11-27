# Sensitive JSON Sanitizers Preserved Secret Values

## Description
The shared JSON sanitizers in the backend, agent, and web UI renamed sensitive keys but still preserved the original value under the redacted key. This left a leak path for plaintext secrets, ciphertext blobs, password values, and API keys in sanitized JSON responses and debug views.

## Failed Surface

- backend schema sanitization
- agent job result sanitization
- frontend `JsonBlock` display sanitization

## Expected Behavior
When a key is classified as sensitive, both of these should happen:

- the key name should be replaced with a redacted placeholder
- the value should be replaced with a fixed redacted marker

## Actual Behavior
Sensitive key names were hidden, but values such as `ciphertext`, stored secret plaintext, token hashes, or password-like strings could still be rendered if they did not match the token-pattern sanitizer.

## Possible Cause
`sanitize_json_mapping()` and the frontend `sanitizeValueForDisplay()` helper reused the normal recursive value sanitizer even after they had already identified the key as sensitive.

## Fix
Updated the shared sanitizers in:

- `apps/api/app/core/security.py`
- `apps/agent/forgebox_agent/security.py`
- `apps/web/lib/safe-display.ts`

Sensitive keys now redact the value to `[REDACTED]` instead of recursively preserving the original payload.

## Regression Test

- `apps/api/tests/test_template_parameter_contracts.py::test_sanitize_json_mapping_redacts_sensitive_keys_and_values`
- `apps/agent/tests/test_template_parameter_contracts.py::test_agent_side_json_sanitizer_redacts_sensitive_keys_and_values`
- `apps/web/tests/safe-display.test.ts`
- `apps/web/tests/json-block.test.tsx`

## Retest
The focused backend, agent, and frontend regression suites were rerun after the fix and passed.
