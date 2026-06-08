# Stage 14E

Stage 14E adds the frontend UX for stored secret metadata and parameterized app template deploys.

## Secret UI

The web app now includes:

- `/secrets`
- `/secrets/[id]`
- `/secrets/new`

Secrets are shown as metadata only. The UI renders:

- `name`
- `description`
- `scope`
- `created_at`
- `last_used_at`
- deleted status

The UI does not render plaintext values, encrypted payloads, or token hashes.

## Create Flow

`/secrets/new` accepts:

- name
- description
- write-only secret value

Scope is fixed to `global` in Stage 14E.

After a successful create, the user is redirected to the detail page. The form clears the write-only value before redirect, and the value is never shown again.

## Template Parameter UX

`/app-templates/[template_id]` now renders deploy inputs from template metadata:

- plain parameters render typed inputs
- secret requirements render stored-secret selectors
- deploy payloads submit `secret_id` references instead of plaintext

The form still rejects arbitrary Compose, image, port, volume, and raw environment overrides.

## Redaction

Frontend JSON rendering now redacts secret-like keys more conservatively:

- token-like strings are masked
- secret-like keys are renamed before display
- encrypted-value style keys are hidden

This keeps runtime payloads and metadata views aligned with the backend redaction contract added in earlier Stage 14 work.

## Limitations

Stage 14E does not add:

- secret reveal
- secret rotation
- external vault integrations
- file or certificate secrets
- arbitrary env var entry
- arbitrary Compose YAML or runtime overrides
