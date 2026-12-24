"""Data models for infra-reader.

All models are plain Python dataclasses with type hints. They are designed
to be JSON-serializable and easy to transform into CSV / Markdown / table
output.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any


@dataclass(slots=True)
class Resource:
    """A single Azure resource discovered during a scan."""

    id: str
    name: str
    type: str
    resource_group: str
    subscription_id: str
    subscription_name: str
    location: str
    tags: dict[str, str] = field(default_factory=dict)
    properties: dict[str, Any] = field(default_factory=dict)
    managed_by: str | None = None
    sku: str | None = None
    kind: str | None = None
    provisioning_state: str | None = None
    discovered_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        """Return a plain-dict representation suitable for JSON export."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Resource":
        """Reconstruct a :class:`Resource` from a serialized dict."""
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    @property
    def provider_namespace(self) -> str:
        """Return the resource provider namespace portion of the type."""
        return self.type.split("/")[0] if "/" in self.type else self.type


@dataclass(slots=True)
class ResourceSummary:
    """Aggregated summary of discovered resources."""

    total_resources: int = 0
    total_subscriptions: int = 0
    total_resource_groups: int = 0
    total_locations: int = 0
    resources_by_type: dict[str, int] = field(default_factory=dict)
    resources_by_rg: dict[str, int] = field(default_factory=dict)
    resources_by_location: dict[str, int] = field(default_factory=dict)
    resources_by_subscription: dict[str, int] = field(default_factory=dict)
    resources_with_tags: int = 0
    resources_without_tags: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ResourceSummary":
        """Reconstruct a :class:`ResourceSummary` from a serialized dict."""
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass(slots=True)
class ScanResult:
    """Result of a full infrastructure scan across one subscription."""

    subscription_id: str
    subscription_name: str
    resources: list[Resource] = field(default_factory=list)
    summary: ResourceSummary = field(default_factory=ResourceSummary)
    scanned_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    duration_seconds: float = 0.0
    error: str | None = None

    @property
    def resource_count(self) -> int:
        return len(self.resources)

    def to_dict(self) -> dict[str, Any]:
        return {
            "subscription_id": self.subscription_id,
            "subscription_name": self.subscription_name,
            "scanned_at": self.scanned_at,
            "duration_seconds": self.duration_seconds,
            "error": self.error,
            "resource_count": self.resource_count,
            "summary": self.summary.to_dict(),
            "resources": [r.to_dict() for r in self.resources],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScanResult":
        """Reconstruct a :class:`ScanResult` from a serialized dict."""
        resources = [Resource.from_dict(r) for r in data.get("resources", [])]
        summary = ResourceSummary.from_dict(data.get("summary", {}))
        return cls(
            subscription_id=data.get("subscription_id", ""),
            subscription_name=data.get("subscription_name", ""),
            resources=resources,
            summary=summary,
            scanned_at=data.get("scanned_at", ""),
            duration_seconds=data.get("duration_seconds", 0.0),
            error=data.get("error"),
        )


@dataclass(slots=True)
class MultiSubscriptionScanResult:
    """Aggregated result of scanning multiple subscriptions."""

    results: list[ScanResult] = field(default_factory=list)
    total_resources: int = 0
    scanned_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    duration_seconds: float = 0.0

    @property
    def subscription_count(self) -> int:
        return len(self.results)

    @property
    def successful_subscriptions(self) -> int:
        return sum(1 for r in self.results if r.error is None)

    @property
    def failed_subscriptions(self) -> int:
        return sum(1 for r in self.results if r.error is not None)

    def all_resources(self) -> list[Resource]:
        """Flatten all resources from every subscription result."""
        return [r for result in self.results for r in result.resources]

    def to_dict(self) -> dict[str, Any]:
        return {
            "scanned_at": self.scanned_at,
            "duration_seconds": self.duration_seconds,
            "subscription_count": self.subscription_count,
            "successful_subscriptions": self.successful_subscriptions,
            "failed_subscriptions": self.failed_subscriptions,
            "total_resources": self.total_resources,
            "results": [r.to_dict() for r in self.results],
        }
