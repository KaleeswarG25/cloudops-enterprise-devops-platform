"""Day-2 management operations on Azure resources.

Goes beyond read-only scanning to provide operations such as:
- Tag management (add / remove / replace)
- Compliance checking against required tags
- Bulk resource grouping and summary

All management actions invoke the Azure CLI and are intentionally safe
(read-modify-write on tags only; no resource creation/deletion).
"""

from __future__ import annotations

import json
from typing import Any

from infra_reader.client import AzureClient
from infra_reader.collector import ResourceCollector
from infra_reader.exceptions import InfraReaderError, ValidationError


class ResourceManager:
    """Day-2 management operations on Azure resources.

    Parameters
    ----------
    client:
        An authenticated :class:`AzureClient`.
    collector:
        A :class:`ResourceCollector` for discovery.
    """

    def __init__(self, client: AzureClient, collector: ResourceCollector) -> None:
        self.client = client
        self.collector = collector

    # ------------------------------------------------------------------ #
    # Tag management
    # ------------------------------------------------------------------ #
    def add_tags(
        self,
        resource_id: str,
        tags: dict[str, str],
        subscription_id: str | None = None,
    ) -> dict[str, Any]:
        """Add or overwrite tags on a single resource.

        Tags are merged with existing tags (new keys added, existing
        keys overwritten).
        """
        self._validate_tags(tags)
        resource = self.collector.get_resource_by_id(resource_id)
        merged = {**resource.tags, **tags}
        return self._write_tags(resource_id, merged, subscription_id)

    def remove_tags(
        self,
        resource_id: str,
        tag_keys: list[str],
        subscription_id: str | None = None,
    ) -> dict[str, Any]:
        """Remove tags by key from a single resource."""
        resource = self.collector.get_resource_by_id(resource_id)
        merged = {k: v for k, v in resource.tags.items() if k not in tag_keys}
        return self._write_tags(resource_id, merged, subscription_id)

    def set_tags(
        self,
        resource_id: str,
        tags: dict[str, str],
        subscription_id: str | None = None,
    ) -> dict[str, Any]:
        """Replace all tags on a single resource."""
        self._validate_tags(tags)
        return self._write_tags(resource_id, tags, subscription_id)

    def _write_tags(
        self,
        resource_id: str,
        tags: dict[str, str],
        subscription_id: str | None = None,
    ) -> dict[str, Any]:
        cmd = [
            "resource",
            "tag",
            "--ids",
            resource_id,
            "--tags",
            *self._flatten_tags(tags),
            "--output",
            "json",
        ]
        if subscription_id:
            cmd.extend(["--subscription", subscription_id])
        result = self.client._run(cmd)
        try:
            return _parse_json(result)
        except Exception as exc:  # pragma: no cover - CLI failures
            raise InfraReaderError(
                f"Failed to write tags for {resource_id}: {exc}",
                hint="Verify you have write access to the resource.",
            ) from exc

    @staticmethod
    def _flatten_tags(tags: dict[str, str]) -> list[str]:
        flat: list[str] = []
        for k, v in tags.items():
            flat.append(f"{k}={v}")
        return flat

    @staticmethod
    def _validate_tags(tags: dict[str, str]) -> None:
        if not tags:
            raise ValidationError(
                "Tags dict must not be empty.",
                hint="Provide at least one key=value tag pair.",
            )
        for k, v in tags.items():
            if not k or not isinstance(k, str):
                raise ValidationError(
                    f"Invalid tag key: {k!r}",
                    hint="Tag keys must be non-empty strings.",
                )
            if v is None:
                raise ValidationError(
                    f"Invalid tag value for key {k!r}: None",
                    hint="Tag values must be strings.",
                )

    # ------------------------------------------------------------------ #
    # Compliance
    # ------------------------------------------------------------------ #
    def check_compliance(
        self,
        required_tags: dict[str, str],
        subscription_id: str | None = None,
        resource_group: str | None = None,
    ) -> dict[str, Any]:
        """Check which resources are missing required tags.

        Returns a dict with ``compliant`` and ``non_compliant`` lists,
        each containing resource summaries.
        """
        result = self.collector.scan_subscription(
            subscription_id=subscription_id,
            resource_group=resource_group,
        )
        if result.error:
            return {
                "subscription_id": result.subscription_id,
                "error": result.error,
                "compliant": [],
                "non_compliant": [],
            }

        compliant: list[dict[str, Any]] = []
        non_compliant: list[dict[str, Any]] = []

        for r in result.resources:
            missing = [k for k, v in required_tags.items() if r.tags.get(k) != v]
            entry = {
                "id": r.id,
                "name": r.name,
                "type": r.type,
                "resource_group": r.resource_group,
                "location": r.location,
                "missing_tags": missing,
                "current_tags": r.tags,
            }
            if missing:
                non_compliant.append(entry)
            else:
                compliant.append(entry)

        return {
            "subscription_id": result.subscription_id,
            "subscription_name": result.subscription_name,
            "total_scanned": result.resource_count,
            "compliant_count": len(compliant),
            "non_compliant_count": len(non_compliant),
            "compliant": compliant,
            "non_compliant": non_compliant,
        }

    # ------------------------------------------------------------------ #
    # Bulk operations
    # ------------------------------------------------------------------ #
    def bulk_add_tags(
        self,
        tags: dict[str, str],
        subscription_id: str | None = None,
        resource_group: str | None = None,
        resource_type: str | None = None,
    ) -> dict[str, Any]:
        """Add tags to all matching resources in a subscription."""
        result = self.collector.scan_subscription(
            subscription_id=subscription_id,
            resource_group=resource_group,
            resource_type=resource_type,
        )
        if result.error:
            return {"error": result.error, "updated": [], "failed": []}

        updated: list[str] = []
        failed: list[dict[str, str]] = []
        for r in result.resources:
            try:
                self.add_tags(r.id, tags, subscription_id=r.subscription_id)
                updated.append(r.id)
            except Exception as exc:  # pragma: no cover - per-resource failures
                failed.append({"id": r.id, "error": str(exc)})

        return {
            "subscription_id": result.subscription_id,
            "tags_applied": tags,
            "updated_count": len(updated),
            "failed_count": len(failed),
            "updated": updated,
            "failed": failed,
        }


def _parse_json(text: str) -> dict[str, Any]:
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise InfraReaderError(
            f"Failed to parse management response: {exc}",
            hint="Check Azure CLI output format.",
        ) from exc
