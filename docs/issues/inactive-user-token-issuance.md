# Inactive User Token Issuance

## Summary

Before the Stage 13D audit, the backend token helper could mint a JWT for an inactive user if that helper was called directly.

Public login was already protected because credential authentication rejected inactive users first, but the lower-level token helper did not enforce the same invariant.

## Risk

- internal callers could accidentally issue a valid Bearer token for an inactive account
- the gap was inconsistent with the runtime auth dependency, which already rejected inactive users on request authentication
- the service boundary was weaker than the intended security model

## Fix

Stage 13D hardens `apps/api/app/services/auth.py` so access-token creation rejects inactive users.

Regression coverage now verifies:

- inactive users cannot receive access tokens from the helper
- a previously minted token is rejected after the user is deactivated

## Outcome

Token issuance and token verification now enforce the same active-user rule.
