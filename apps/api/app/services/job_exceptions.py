class JobValidationError(Exception):
    pass


class JobNotFoundError(Exception):
    pass


class JobConflictError(Exception):
    pass


class JobAccessError(Exception):
    pass
