class HealthValidationError(ValueError):
    """Raised when a health, alert-rule, or incident payload is invalid."""


class HealthNotFoundError(LookupError):
    """Raised when a requested health, alert-rule, or incident resource does not exist."""


class HealthConflictError(RuntimeError):
    """Raised when a requested health mutation conflicts with current state."""
