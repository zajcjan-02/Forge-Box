class SecretValidationError(ValueError):
    """Raised when a secret contract or payload is invalid."""


class SecretNotFoundError(LookupError):
    """Raised when a requested secret does not exist."""


class SecretConflictError(RuntimeError):
    """Raised when a requested secret mutation conflicts with current state."""


class SecretConfigurationError(RuntimeError):
    """Raised when the secret store encryption configuration is invalid."""
