# Stage 16A

Stage 16A defines the health, alert, and incident safety contract before ForgeBox evaluates probes, triggers alerts, creates incidents, or adds frontend health pages.

## Why Stage 16 Is Split

Health monitoring becomes dangerous quickly if the platform accepts arbitrary commands, arbitrary URLs, or raw network coordinates. ForgeBox needs the contract first so later stages can add health evaluation without creating a shell-execution or network-scanning feature by accident.

Stage 16A adds only:

- health target terminology
- health status taxonomy
- alert severities and sources
- alert rule type contracts
- incident lifecycle validation
- probe-definition safety validation
- alert and incident payload redaction
- agent and backend contract-only skeletons

Stage 16A does not add:

- live probe execution
- alert evaluation
- incident creation
- notifications
- scheduling loops
- frontend dashboards

## Allowed Health Targets

ForgeBox Stage 16A allows these active health target types:

- `node`
- `agent`
- `deployment`
- `gateway_route`
- `backup_run`
- `restore_run`

These target types are reserved and rejected for active checks in Stage 16A:

- `external_url`
- `external_host`
- `custom_tcp`
- `custom_command`

The contract is intentionally strict. Future probes must reference ForgeBox-owned resources such as deployment IDs, gateway-route IDs, or agent IDs instead of raw URLs, hosts, IP ranges, or custom commands.

## Forbidden Arbitrary Probes

Stage 16A rejects probe definitions that contain dangerous keys or raw network targets.

Blocked probe shapes include fields such as:

- `command`
- `shell`
- `args`
- `script`
- `url`
- `host`
- `ip`
- `cidr`
- `ports`
- `headers`
- `token`
- `secret`
- `password`
- `api_key`

Probe definitions also reject raw URL, IP, and CIDR values even when they appear under otherwise harmless field names.

## Health Status Taxonomy

ForgeBox Stage 16A centralizes health statuses as:

- `unknown`
- `healthy`
- `degraded`
- `unhealthy`
- `stale`
- `checking`
- `check_failed`
- `not_applicable`

This keeps the platform on one status language instead of letting features invent their own incompatible states.

## Alert Severity Taxonomy

Active severities:

- `info`
- `warning`
- `critical`

Reserved but inactive in Stage 16A:

- `emergency`

## Incident Lifecycle

Incident statuses:

- `open`
- `acknowledged`
- `resolved`
- `muted`
- `closed`
- `unknown`

Allowed transitions:

- `open -> acknowledged -> resolved -> closed`
- `open -> resolved -> closed`
- `open -> muted -> resolved -> closed`

Examples that remain forbidden:

- `closed -> open`
- `resolved -> open`
- `acknowledged -> unknown`

## Payload Redaction

Alert and incident payloads pass through the Stage 14 redaction helpers before they are accepted by the contract.

That means ForgeBox removes or redacts sensitive material such as:

- plaintext secrets
- agent or join tokens
- authorization headers
- cookie values
- password values
- API keys

Stage 16A stores the safety rule now so later alerting stages do not become a new leak path.

## Future Stages

- Stage 16B will add backend health state, alert rules, and incident API behavior.
- Stage 16C will add agent health probes and deployment health reporting.
- Stage 16D will refactor backend and agent alert handling for noise control.
- Stage 16E will add the frontend health dashboard and incident timeline.

The Stage 16A result is intentionally narrow:

`ForgeBox has a strict health and incident contract, but cannot trigger alerts yet.`
