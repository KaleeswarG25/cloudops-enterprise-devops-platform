"""infra-reader package.

Production-grade Azure infrastructure reader plugin: discover, enumerate,
manage, and export all Azure resources across subscriptions using the Azure CLI.
"""

__version__ = "1.0.0"
__author__ = "DevOps Engineer"
__email__ = "devops@example.invalid"
__license__ = "MIT"

from infra_reader.client import AzureClient
from infra_reader.collector import ResourceCollector
from infra_reader.config import Config
from infra_reader.exceptions import (
    AzureCliError,
    AuthenticationError,
    ConfigurationError,
    InfraReaderError,
    ResourceNotFoundError,
    SubscriptionError,
)
from infra_reader.formatter import Formatter, FormatType
from infra_reader.management import ResourceManager
from infra_reader.models import Resource, ResourceSummary, ScanResult

__all__ = [
    "__version__",
    "__author__",
    "__email__",
    "__license__",
    "AzureClient",
    "ResourceCollector",
    "Config",
    "ResourceManager",
    "AzureCliError",
    "AuthenticationError",
    "ConfigurationError",
    "InfraReaderError",
    "ResourceNotFoundError",
    "SubscriptionError",
    "Formatter",
    "FormatType",
    "Resource",
    "ResourceSummary",
    "ScanResult",
]
