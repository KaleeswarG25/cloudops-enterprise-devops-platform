"""Resource collector: discovers and normalizes Azure resources.

The collector wraps :class:`AzureClient` and turns raw ARM JSON into typed
:class:`Resource` models, aggregates summaries, and supports multi-subscription
scans with filtering by resource group, type, location, and tags.
"""

from __future__ import annotations

import time
from typing import Any

from infra_reader.client import AzureClient
from infra_reader.config import Config
from infra_reader.exceptions import SubscriptionError
from infra_reader.models import (
    MultiSubscriptionScanResult,
    Resource,
    ResourceSummary,
    ScanResult,
)


class ResourceCollector:
    """Collects Azure resources across subscriptions using the Azure CLI.

    Parameters
    ----------
    client:
        An authenticated :class:`AzureClient` instance.
    config:
        Runtime :class:`Config` (optional).
    """

    def __init__(self, client: AzureClient, config: Config | None = None) -> None:
        self.client = client
        self.config = config or Config.load()

    # ------------------------------------------------------------------ #
    # High-level scans
    # ------------------------------------------------------------------ #
    def scan_subscription(
        self,
        subscription_id: str | None = None,
        resource_group: str | None = None,
        resource_type: str | None = None,
        tag: str | None = None,
    ) -> ScanResult:
        """Scan a single subscription and return typed results.

        Parameters
        ----------
        subscription_id:
            Target subscription. Falls back to config default, then CLI default.
        resource_group, resource_type, tag:
            Optional filters passed to ``az resource list``.
        """
        start = time.perf_counter()
        sub = self._resolve_subscription(subscription_id)

        try:
            raw_resources = self.client.list_resources(
                subscription_id=sub["id"],
                resource_group=resource_group,
                resource_type=resource_type,
                tag=tag,
            )
        except Exception as exc:  # pragma: no cover - network/CLI failures
            duration = time.perf_counter() - start
            return ScanResult(
                subscription_id=sub["id"],
                subscription_name=sub.get("name", sub["id"]),
                error=str(exc),
                duration_seconds=duration,
            )

        resources = [self._normalize(raw, sub) for raw in raw_resources]
        summary = self._build_summary(resources, sub["id"])
        duration = time.perf_counter() - start

        return ScanResult(
            subscription_id=sub["id"],
            subscription_name=sub.get("name", sub["id"]),
            resources=resources,
            summary=summary,
            duration_seconds=duration,
        )

    def scan_all_subscriptions(
        self,
        resource_group: str | None = None,
        resource_type: str | None = None,
        tag: str | None = None,
    ) -> MultiSubscriptionScanResult:
        """Scan every accessible subscription and aggregate results."""
        start = time.perf_counter()
        subscriptions = self.client.list_subscriptions()
        if not subscriptions:
            return MultiSubscriptionScanResult(
                duration_seconds=time.perf_counter() - start,
            )

        results: list[ScanResult] = []
        for sub in subscriptions:
            sub_id = sub.get("id")
            sub_name = sub.get("name", sub_id)
            try:
                result = self.scan_subscription(
                    subscription_id=sub_id,
                    resource_group=resource_group,
                    resource_type=resource_type,
                    tag=tag,
                )
            except Exception as exc:  # pragma: no cover - per-sub failures
                result = ScanResult(
                    subscription_id=sub_id or "unknown",
                    subscription_name=sub_name,
                    error=str(exc),
                    duration_seconds=0.0,
                )
            results.append(result)

        total = sum(r.resource_count for r in results)
        duration = time.perf_counter() - start
        return MultiSubscriptionScanResult(
            results=results,
            total_resources=total,
            duration_seconds=duration,
        )

    def get_resource_by_id(self, resource_id: str) -> Resource:
        """Fetch a single resource by full ARM ID and normalize it."""
        raw = self.client.get_resource(resource_id)
        # Extract subscription id from ARM ID: /subscriptions/{id}/...
        parts = resource_id.split("/")
        subscription_id = parts[2] if len(parts) > 2 else "unknown"
        sub = self._lookup_subscription(subscription_id)
        return self._normalize(raw, sub)

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _resolve_subscription(self, subscription_id: str | None) -> dict[str, Any]:
        if subscription_id:
            sub = self._lookup_subscription(subscription_id)
            if sub is None:
                raise SubscriptionError(
                    f"Subscription not found or inaccessible: {subscription_id}",
                    hint="Run `az account list` to see accessible subscriptions.",
                )
            return sub

        default = self.config.default_subscription
        if default:
            sub = self._lookup_subscription(default)
            if sub is not None:
                return sub

        cli_default = self.client.get_default_subscription()
        if cli_default is not None:
            return cli_default

        # Fall back to first available subscription
        subs = self.client.list_subscriptions()
        if subs:
            return subs[0]
        raise SubscriptionError(
            "No accessible subscriptions found.",
            hint="Run `az login` and ensure you have at least one subscription.",
        )

    def _lookup_subscription(self, subscription_id: str) -> dict[str, Any] | None:
        for sub in self.client.list_subscriptions():
            if sub.get("id") == subscription_id:
                return sub
        return None

    @staticmethod
    def _normalize(raw: dict[str, Any], subscription: dict[str, Any]) -> Resource:
        tags = raw.get("tags") or {}
        if not isinstance(tags, dict):
            tags = {}
        # Normalize tag values to strings
        clean_tags = {str(k): str(v) for k, v in tags.items()}

        return Resource(
            id=str(raw.get("id", "")),
            name=str(raw.get("name", "")),
            type=str(raw.get("type", "")),
            resource_group=str(raw.get("resourceGroup", "")),
            subscription_id=str(subscription.get("id", "")),
            subscription_name=str(subscription.get("name", "")),
            location=str(raw.get("location", "global")),
            tags=clean_tags,
            properties={
                k: v
                for k, v in raw.items()
                if k not in ("id", "name", "type", "resourceGroup", "location", "tags")
            },
            managed_by=raw.get("managedBy"),
            sku=((raw.get("sku") or {}).get("name") if isinstance(raw.get("sku"), dict) else None),
            kind=raw.get("kind"),
            provisioning_state=raw.get("provisioningState"),
        )

    @staticmethod
    def _build_summary(resources: list[Resource], subscription_id: str) -> ResourceSummary:
        summary = ResourceSummary()
        summary.total_resources = len(resources)
        summary.resources_by_subscription[subscription_id] = len(resources)

        for r in resources:
            summary.resources_by_type[r.type] = summary.resources_by_type.get(r.type, 0) + 1
            summary.resources_by_rg[r.resource_group] = (
                summary.resources_by_rg.get(r.resource_group, 0) + 1
            )
            summary.resources_by_location[r.location] = (
                summary.resources_by_location.get(r.location, 0) + 1
            )
            if r.tags:
                summary.resources_with_tags += 1
            else:
                summary.resources_without_tags += 1

        summary.total_subscriptions = 1
        summary.total_resource_groups = len(summary.resources_by_rg)
        summary.total_locations = len(summary.resources_by_location)
        return summary
