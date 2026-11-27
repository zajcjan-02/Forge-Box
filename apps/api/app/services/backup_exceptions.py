class BackupValidationError(ValueError):
    """Raised when a backup contract or payload is invalid."""


class BackupNotFoundError(LookupError):
    """Raised when a requested backup policy, run, or event parent does not exist."""


class BackupConflictError(RuntimeError):
    """Raised when a requested backup mutation conflicts with current backup state."""
