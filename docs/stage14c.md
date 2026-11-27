# ForgeBox Stage 14C

## Title

Stage 14C is **Parameterized Template Deployment and Secret Injection**.

## Result

ForgeBox can now deploy curated templates with:

- validated non-secret template parameters
- validated references to stored secrets
- agent-only execution-context fetches that return plaintext secrets only to the assigned job
- runtime `.env` injection inside the ForgeBox agent runtime directory

Stage 14C stays intentionally conservative:

- only built-in curated templates are supported
- only `existing_secret_ref` secret sources are supported
- arbitrary env maps, compose fragments, images, ports, volumes, and shell execution are still blocked

The result is:

> ForgeBox can safely deploy curated parameterized templates with encrypted secret references, without placing plaintext secrets in deployment records or job payloads.

## Template Contract

Built-in templates may now define:

- `parameters`
- `secrets`

Stage 14C currently ships:

- `whoami`
- `whoami-parameterized`

`whoami-parameterized` demonstrates:

- a validated string parameter named `site_name`
- a required `admin_password` secret reference resolved from the backend secret store

## Deploy Request

Template deploy requests now accept:

```json
{
  "agent_id": "uuid",
  "deployment_name": "safe-name",
  "parameters": {
    "site_name": "ForgeBox Demo"
  },
  "secrets": {
    "admin_password": {
      "secret_id": "uuid"
    }
  }
}
```

Only template-defined parameter names and secret names are accepted.

## Secret Handling

Stage 14C keeps plaintext secrets out of:

- deployment list/detail responses
- deployment metadata returned to human API clients
- job payloads
- agent job completion payloads
- agent job failure payloads

Plaintext secret values are returned only by:

- `POST /api/v1/agents/deployments/{deployment_id}/execution-context`

That route requires:

- the assigned `agent_id`
- the matching `agent_token`
- the linked `job_id`

The backend verifies the job, deployment, agent ownership, and template linkage before returning context.

## Agent Runtime

For parameterized templates, the agent now:

- fetches execution context before deploy
- validates template parameters again locally
- validates resolved plaintext secret values before writing them
- writes `.env` under the runtime compose directory
- attempts best-effort `0600` permissions on `.env`
- renders trusted Compose from the built-in template only

Stage 14C still does not support:

- generated secrets
- secret rotation
- external vaults
- file, certificate, or SSH-key secret types
- arbitrary user-authored compose YAML
