class RepositoryError(Exception):
    """Base error raised by repository persistence operations."""


class ProfileNotFoundError(RepositoryError):
    """Raised when a target developer profile does not exist."""


class DuplicateProfileError(RepositoryError):
    """Raised when a developer profile slug conflicts with an existing record."""


class ProviderOwnershipConflictError(RepositoryError):
    """Raised when a provider account is already linked or developer already has one."""


class SessionQuotaExceededError(RepositoryError):
    """Raised when an anonymous browser session exceeds its resource quota."""
