class RestoreValidationError(ValueError):
    """Raised when a restore contract or payload is invalid."""


class RestoreNotFoundError(LookupError):
    """Raised when a requested restore run or event parent does not exist."""


class RestoreConflictError(RuntimeError):
    """Raised when a requested restore mutation conflicts with current restore state."""
