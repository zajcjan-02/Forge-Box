# Issue

Audit message sanitizers only redacted ForgeBox token patterns. They did not consistently block inline bearer-style strings, traceback-like strings, or password/secret-style inline values inside the audit `message` field.

## Impact

- a caller could persist sensitive inline text in audit event messages even though audit metadata redaction was already stricter

## Fix

- Stage 15D aligns backend and agent audit message sanitization with the stricter string redaction rules already used for audit metadata values

## Scope

- backend and agent hardening only
- no new product functionality
