# ForgeBox Stage 14A

## Title

Stage 14A is **Secret and Template Parameter Safety Contracts**.

## Why Stage 14 Is Split

Secrets are high-risk data.

ForgeBox cannot move from trusted built-in templates to real application configuration in a
single step without increasing the chance of secret leaks, unsafe runtime payloads, or
arbitrary deployment behavior.

Stage 14 is therefore split so the safety contract exists before any secret storage or
injection exists:

- Stage 14A defines parameter and secret terminology, allowed types, validation rules, and
  redaction helpers.
- Stage 14B will introduce encrypted backend secret storage.
- Stage 14C will introduce parameterized template deployment and controlled secret injection.
- Later stages will handle refactors, frontend UX, and final endpoint hardening.

Stage 14A does **not** persist secrets and does **not** inject secrets into deployments.

## Parameter Types

Allowed plain template parameter types:

- `string`
- `number`
- `boolean`
- `enum`
- `hostname_label`
- `slug`
- `port_from_safe_range`

Allowed secret template parameter type:

- `secret`

Reserved but not implemented in Stage 14A:

- `file_secret`
- `certificate`
- `ssh_key`
- `oauth_client_secret`

Forbidden parameter types:

- `raw_env_map`
- `raw_compose_fragment`
- `raw_docker_args`
- `host_path`
- `volume_mount`
- `privileged_flag`
- `network_mode`
- `device`
- `capability`

## Secret Source Types

Stage 14A defines these secret source terms:

- `generated`
- `user_provided`
- `existing_secret_ref`

Unknown secret source types are rejected.

## Metadata Contract

Templates may now describe parameter contracts with a `parameters` array in template metadata.
This is a schema contract only. It does not carry secret values.

Parameter names must match:

```txt
^[a-z][a-z0-9_]{1,63}$
```

The contract rejects:

- unknown parameter types
- reserved or forbidden parameter types
- missing or unsafe parameter names
- duplicate parameter names
- secret parameters with plaintext defaults
- runtime `value` fields inside template metadata

## Redaction Rules

Stage 14A adds dedicated helpers for secret-like mappings:

- `contains_sensitive_key(key)`
- `redact_sensitive_value(value)`
- `redact_sensitive_mapping(data)`

These helpers preserve keys and replace sensitive values with `[REDACTED]`.

Sensitive key families include:

- `token`
- `secret`
- `password`
- `credential`
- `api_key`
- `private_key`
- `agent_token`
- `join_token`
- `token_hash`

Example:

```json
{
  "admin_password": "[REDACTED]"
}
```

These helpers are separate from the older token and log sanitizers already used by earlier
stages.

## Forbidden Behavior

Stage 14A keeps the core safety boundary intact.

ForgeBox still does **not** allow:

- returning secret values from template list or detail endpoints
- storing plaintext secrets in the database
- logging secret values
- putting secrets in job logs or deployment events
- arbitrary environment variables from users
- arbitrary Compose YAML from users
- host path style template parameters

## Result

After Stage 14A, ForgeBox understands how templates can declare safe parameters and secret
inputs, but it still does not store or inject secrets yet.
