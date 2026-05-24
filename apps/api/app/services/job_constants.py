JOB_STATUS_QUEUED = "queued"
JOB_STATUS_DISPATCHED = "dispatched"
JOB_STATUS_RUNNING = "running"
JOB_STATUS_SUCCEEDED = "succeeded"
JOB_STATUS_FAILED = "failed"
JOB_STATUS_CANCELLED = "cancelled"
JOB_STATUS_REJECTED = "rejected"

JOB_TYPE_AGENT_PING = "agent.ping"
JOB_TYPE_AGENT_COLLECT_METRICS_ONCE = "agent.collect_metrics_once"
JOB_TYPE_AGENT_SELF_CHECK = "agent.self_check"
JOB_TYPE_RUNTIME_CAPABILITIES_INSPECT = "runtime.capabilities.inspect"
JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_SMOKE_APP = "runtime.compose.deploy_smoke_app"
JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE = "runtime.compose.deploy_template"
JOB_TYPE_RUNTIME_COMPOSE_LIST_DEPLOYMENTS = "runtime.compose.list_deployments"
JOB_TYPE_RUNTIME_COMPOSE_STOP_SMOKE_APP = "runtime.compose.stop_smoke_app"
JOB_TYPE_RUNTIME_COMPOSE_REMOVE_SMOKE_APP = "runtime.compose.remove_smoke_app"

AGENT_JOB_TYPES = {
    JOB_TYPE_AGENT_PING,
    JOB_TYPE_AGENT_COLLECT_METRICS_ONCE,
    JOB_TYPE_AGENT_SELF_CHECK,
}
RUNTIME_JOB_TYPES = {
    JOB_TYPE_RUNTIME_CAPABILITIES_INSPECT,
    JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_SMOKE_APP,
    JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE,
    JOB_TYPE_RUNTIME_COMPOSE_LIST_DEPLOYMENTS,
    JOB_TYPE_RUNTIME_COMPOSE_STOP_SMOKE_APP,
    JOB_TYPE_RUNTIME_COMPOSE_REMOVE_SMOKE_APP,
}
ALLOWED_JOB_TYPES = AGENT_JOB_TYPES | RUNTIME_JOB_TYPES
BLOCKED_RUNTIME_PAYLOAD_KEYS = {
    "command",
    "cmd",
    "shell",
    "shell_command",
    "compose_yaml",
    "compose_file",
    "dockerfile",
    "image",
    "ports",
    "volumes",
    "binds",
    "environment",
    "env",
    "privileged",
    "network_mode",
    "host_network",
    "devices",
    "cap_add",
    "cap_drop",
}
ALLOWED_JOB_LOG_LEVELS = {"debug", "info", "warning", "error"}

DEFAULT_JOBS_LIMIT = 50
MAX_JOBS_LIMIT = 200
MAX_JOB_LOG_MESSAGE_LENGTH = 2000

TERMINAL_JOB_STATUSES = {
    JOB_STATUS_SUCCEEDED,
    JOB_STATUS_FAILED,
    JOB_STATUS_CANCELLED,
    JOB_STATUS_REJECTED,
}
