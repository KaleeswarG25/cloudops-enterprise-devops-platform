"""Custom exception hierarchy for infra-reader.

All exceptions inherit from :class:`InfraReaderError` so callers can catch
the base type for any library failure, or a specific subclass for targeted
handling. Each message is actionable and written for operators.
"""


class InfraReaderError(Exception):
    """Base exception for all infra-reader errors."""

    def __init__(self, message: str, hint: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint

    def __str__(self) -> str:
        base = super().__str__()
        if self.hint:
            return f"{base}\nHint: {self.hint}"
        return base


class ConfigurationError(InfraReaderError):
    """Raised when configuration is missing, invalid, or unreadable."""


class AuthenticationError(InfraReaderError):
    """Raised when Azure CLI authentication fails or is not configured."""


class AzureCliError(InfraReaderError):
    """Raised when the Azure CLI binary is missing or a command fails."""

    def __init__(self, message: str, command: str | None = None, hint: str | None = None) -> None:
        super().__init__(message, hint=hint)
        self.command = command


class SubscriptionError(InfraReaderError):
    """Raised when a subscription cannot be found or accessed."""


class ResourceNotFoundError(InfraReaderError):
    """Raised when a requested resource does not exist."""


class ExportError(InfraReaderError):
    """Raised when writing exported data to disk fails."""


class CacheError(InfraReaderError):
    """Raised when reading or writing the local cache fails."""


class ValidationError(InfraReaderError):
    """Raised when user input fails validation."""


__all__ = [
    "InfraReaderError",
    "ConfigurationError",
    "AuthenticationError",
    "AzureCliError",
    "SubscriptionError",
    "ResourceNotFoundError",
    "ExportError",
    "CacheError",
    "ValidationError",
]
