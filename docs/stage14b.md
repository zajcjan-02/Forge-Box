# ForgeBox Stage 14B

## Title

Stage 14B is **Backend Secret Store and Encrypted Secret Values**.

## Result

ForgeBox can now create, list, read, and soft delete stored secrets without ever returning
their plaintext or ciphertext through the API.

Stage 14B is intentionally limited:

- secret values are stored encrypted at rest
- secret metadata is exposed through backend API routes
- no plaintext reveal endpoint exists
- no deployment secret injection exists yet

The result is:

> ForgeBox can safely store encrypted secrets, but cannot deploy with them yet.

## Configuration

Stage 14B adds:

```txt
FORGEBOX_SECRET_KEY
```

This must be a valid Fernet key.

The backend uses that key to encrypt new secrets and decrypt them for future internal-only
use. If the key changes, previously stored secrets can no longer be decrypted.

Local Docker Compose now provides a development default Fernet key. That value is for local
development only and must be replaced in real environments.

## Data Model

Secrets are stored in the `secrets` table with metadata fields plus:

- `encrypted_value`
- `encryption_version`
- `deleted_at`
- `metadata_json`

Stage 14B only accepts the `global` scope even though later stages may add deployment- or
template-scoped secret references.

Secret names must match:

```txt
^[a-z][a-z0-9_-]{1,63}$
```

## API Contract

Stage 14B adds:

- `POST /api/v1/secrets`
- `GET /api/v1/secrets`
- `GET /api/v1/secrets/{secret_id}`
- `DELETE /api/v1/secrets/{secret_id}`

Create accepts plaintext in the request body only. Responses never include:

- `value`
- `encrypted_value`
- decrypted secret plaintext

List and detail endpoints return metadata only.

## Internal Decryption

The backend now exposes an internal service function for future stages:

```python
get_secret_plaintext_for_internal_use(db, secret_id) -> str
```

It is intentionally not routed through the public API.

## Current Limitations

Stage 14B does not yet implement:

- deployment secret injection
- frontend secret management forms
- secret rotation
- external vault integrations
- secret sharing
- public secret reveal endpoints
- file, certificate, or SSH-key secret types
