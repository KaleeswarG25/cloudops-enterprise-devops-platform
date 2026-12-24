"""Local disk cache for scan results.

Caches JSON-serialized scan results with a configurable TTL to avoid
repeated Azure CLI calls for the same subscription within a window.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from infra_reader.exceptions import CacheError
from infra_reader.models import Resource, ResourceSummary, ScanResult


class Cache:
    """TTL-backed JSON cache for :class:`ScanResult` objects."""

    def __init__(self, cache_dir: Path, ttl_seconds: int = 300, enabled: bool = True) -> None:
        self.cache_dir = Path(cache_dir)
        self.ttl_seconds = ttl_seconds
        self.enabled = enabled
        if self.enabled:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def get(self, subscription_id: str) -> ScanResult | None:
        """Return a cached :class:`ScanResult` if present and not expired."""
        if not self.enabled:
            return None
        path = self._cache_path(subscription_id)
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
        cached_at = payload.get("cached_at")
        if cached_at is None:
            return None
        age = time.time() - float(cached_at)
        if age > self.ttl_seconds:
            try:
                path.unlink(missing_ok=True)  # type: ignore[arg-type]
            except OSError:
                pass
            return None
        return self._deserialize(payload)

    def set(self, subscription_id: str, result: ScanResult) -> None:
        """Persist a :class:`ScanResult` to the cache."""
        if not self.enabled:
            return
        path = self._cache_path(subscription_id)
        payload = {
            "cached_at": time.time(),
            "ttl_seconds": self.ttl_seconds,
            "result": result.to_dict(),
        }
        try:
            path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError as exc:
            raise CacheError(
                f"Failed to write cache file {path}: {exc}",
                hint="Check cache directory permissions and disk space.",
            ) from exc

    def clear(self, subscription_id: str | None = None) -> None:
        """Remove cache file(s). If subscription_id is None, clear all."""
        if not self.enabled or not self.cache_dir.exists():
            return
        if subscription_id:
            self._cache_path(subscription_id).unlink(missing_ok=True)  # type: ignore[arg-type]
        else:
            for file in self.cache_dir.glob("*.json"):
                try:
                    file.unlink()
                except OSError:
                    pass

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _cache_path(self, subscription_id: str) -> Path:
        safe = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in subscription_id)
        return self.cache_dir / f"{safe}.json"

    def _deserialize(self, payload: dict[str, Any]) -> ScanResult:
        result_payload = payload.get("result", {})
        resources = [Resource.from_dict(r) for r in result_payload.get("resources", [])]
        summary = ResourceSummary.from_dict(result_payload.get("summary", {}))
        return ScanResult(
            subscription_id=result_payload.get("subscription_id", ""),
            subscription_name=result_payload.get("subscription_name", ""),
            resources=resources,
            summary=summary,
            scanned_at=result_payload.get("scanned_at", ""),
            duration_seconds=result_payload.get("duration_seconds", 0.0),
            error=result_payload.get("error"),
        )
