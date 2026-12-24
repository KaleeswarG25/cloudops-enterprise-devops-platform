"""Output formatters for scan results.

Supported formats:
- ``json``      - machine-readable JSON
- ``csv``       - flat CSV of resources
- ``table``     - rich console table (default)
- ``markdown``  - GitHub-flavored Markdown report
- ``summary``   - human-readable summary only
"""

from __future__ import annotations

import csv
import io
import json

try:
    from tabulate import tabulate
except ImportError:  # pragma: no cover
    tabulate = None  # type: ignore[assignment]

try:
    import colorama
    from colorama import Fore, Style

    colorama.init(autoreset=True)
except ImportError:  # pragma: no cover - Windows-only nicety

    class _Dummy:
        def __getattr__(self, name):  # type: ignore[no-any-return]
            return ""

    Fore = _Dummy()  # type: ignore[assignment]
    Style = _Dummy()  # type: ignore[assignment]

from infra_reader.models import (
    MultiSubscriptionScanResult,
    Resource,
    ScanResult,
)

FormatType = str

JSON = "json"
CSV = "csv"
TABLE = "table"
MARKDOWN = "markdown"
SUMMARY = "summary"

SUPPORTED_FORMATS = {JSON, CSV, TABLE, MARKDOWN, SUMMARY}


class Formatter:
    """Formats scan results into strings or files."""

    def __init__(self, color_output: bool = True) -> None:
        self.color_output = color_output

    # ------------------------------------------------------------------ #
    # Public entry points
    # ------------------------------------------------------------------ #
    def format_result(self, result: ScanResult, fmt: FormatType = TABLE) -> str:
        """Format a single-subscription scan result."""
        fmt = fmt.lower()
        if fmt not in SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported format: {fmt}. Use one of {sorted(SUPPORTED_FORMATS)}")

        if fmt == JSON:
            return self._json(result)
        if fmt == CSV:
            return self._csv(result.resources)
        if fmt == MARKDOWN:
            return self._markdown(result)
        if fmt == SUMMARY:
            return self._summary(result)
        return self._table(result)

    def format_multi(self, result: MultiSubscriptionScanResult, fmt: FormatType = TABLE) -> str:
        """Format a multi-subscription scan result."""
        fmt = fmt.lower()
        if fmt not in SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported format: {fmt}. Use one of {sorted(SUPPORTED_FORMATS)}")

        if fmt == JSON:
            return self._json_multi(result)
        if fmt == CSV:
            return self._csv(result.all_resources())
        if fmt == MARKDOWN:
            return self._markdown_multi(result)
        if fmt == SUMMARY:
            return self._summary_multi(result)
        return self._table_multi(result)

    def export_to_file(
        self,
        content: str,
        output_dir,
        filename: str,
        fmt: FormatType,
    ) -> str:
        """Write formatted content to a file and return the path."""
        from pathlib import Path

        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / filename
        try:
            path.write_text(content, encoding="utf-8")
        except OSError as exc:
            from infra_reader.exceptions import ExportError

            raise ExportError(
                f"Failed to write export file {path}: {exc}",
                hint="Check directory permissions and disk space.",
            ) from exc
        return str(path)

    # ------------------------------------------------------------------ #
    # Format builders
    # ------------------------------------------------------------------ #
    def _table(self, result: ScanResult) -> str:
        lines: list[str] = []
        lines.append(
            self._header(f"Subscription: {result.subscription_name} " f"({result.subscription_id})")
        )
        lines.append(
            f"Scanned at: {result.scanned_at}  |  " f"Duration: {result.duration_seconds:.2f}s"
        )
        if result.error:
            lines.append(f"{Fore.RED}ERROR: {result.error}{Style.RESET_ALL}")
            return "\n".join(lines)

        summary = result.summary
        lines.append("")
        lines.append(self._section("SUMMARY"))
        lines.append(f"  Total resources : {summary.total_resources}")
        lines.append(f"  Resource groups : {summary.total_resource_groups}")
        lines.append(f"  Locations       : {summary.total_locations}")
        lines.append(f"  With tags       : {summary.resources_with_tags}")
        lines.append(f"  Without tags    : {summary.resources_without_tags}")

        if result.resources:
            lines.append("")
            lines.append(self._section("RESOURCES"))
            lines.append(self._resource_table(result.resources))

        return "\n".join(lines)

    def _markdown(self, result: ScanResult) -> str:
        lines: list[str] = []
        lines.append("# Azure Infrastructure Scan Report")
        lines.append("")
        lines.append(
            f"- **Subscription:** {result.subscription_name} " f"(`{result.subscription_id}`)"
        )
        lines.append(f"- **Scanned at:** {result.scanned_at}")
        lines.append(f"- **Duration:** {result.duration_seconds:.2f}s")
        if result.error:
            lines.append(f"- **Status:** ❌ ERROR — {result.error}")
            return "\n".join(lines)

        summary = result.summary
        lines.append("")
        lines.append("## Summary")
        lines.append("")
        lines.append("| Metric | Value |")
        lines.append("|--------|-------|")
        lines.append(f"| Total resources | {summary.total_resources} |")
        lines.append(f"| Resource groups | {summary.total_resource_groups} |")
        lines.append(f"| Locations | {summary.total_locations} |")
        lines.append(f"| Resources with tags | {summary.resources_with_tags} |")
        lines.append(f"| Resources without tags | {summary.resources_without_tags} |")

        if result.resources:
            lines.append("")
            lines.append("## Resources by Type")
            lines.append("")
            lines.append("| Type | Count |")
            lines.append("|------|-------|")
            for rtype, count in sorted(summary.resources_by_type.items(), key=lambda x: -x[1]):
                lines.append(f"| {rtype} | {count} |")

            lines.append("")
            lines.append("## Resource Details")
            lines.append("")
            lines.append("| Name | Type | Resource Group | Location | Provisioning State | Tags |")
            lines.append("|------|------|----------------|----------|--------------------|------|")
            for r in result.resources:
                tag_str = ", ".join(f"{k}={v}" for k, v in r.tags.items()) or "—"
                lines.append(
                    f"| {r.name} | {r.type} | {r.resource_group} | {r.location} | "
                    f"{r.provisioning_state or '—'} | {tag_str} |"
                )

        return "\n".join(lines)

    def _summary(self, result: ScanResult) -> str:
        lines: list[str] = []
        lines.append(f"Subscription : {result.subscription_name} ({result.subscription_id})")
        lines.append(f"Scanned at   : {result.scanned_at}")
        lines.append(f"Duration     : {result.duration_seconds:.2f}s")
        if result.error:
            lines.append(f"Status       : ERROR — {result.error}")
            return "\n".join(lines)
        summary = result.summary
        lines.append(f"Total resources: {summary.total_resources}")
        lines.append(f"Resource groups: {summary.total_resource_groups}")
        lines.append(f"Locations      : {summary.total_locations}")
        lines.append(f"With tags      : {summary.resources_with_tags}")
        lines.append(f"Without tags   : {summary.resources_without_tags}")
        return "\n".join(lines)

    def _csv(self, resources: list[Resource]) -> str:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "id",
                "name",
                "type",
                "resource_group",
                "subscription_id",
                "subscription_name",
                "location",
                "tags",
                "managed_by",
                "sku",
                "kind",
                "provisioning_state",
                "discovered_at",
            ]
        )
        for r in resources:
            writer.writerow(
                [
                    r.id,
                    r.name,
                    r.type,
                    r.resource_group,
                    r.subscription_id,
                    r.subscription_name,
                    r.location,
                    json.dumps(r.tags, sort_keys=True),
                    r.managed_by or "",
                    r.sku or "",
                    r.kind or "",
                    r.provisioning_state or "",
                    r.discovered_at,
                ]
            )
        return output.getvalue()

    def _json(self, result: ScanResult) -> str:
        return json.dumps(result.to_dict(), indent=2, sort_keys=False)

    # Multi-subscription formats
    def _table_multi(self, result: MultiSubscriptionScanResult) -> str:
        lines: list[str] = []
        lines.append(self._header("Azure Infrastructure — Multi-Subscription Scan"))
        lines.append(
            f"Scanned at: {result.scanned_at}  |  " f"Duration: {result.duration_seconds:.2f}s"
        )
        lines.append(
            f"Subscriptions: {result.subscription_count}  |  "
            f"Successful: {result.successful_subscriptions}  |  "
            f"Failed: {result.failed_subscriptions}  |  "
            f"Total resources: {result.total_resources}"
        )
        for sub_result in result.results:
            lines.append("")
            lines.append(
                self._section(
                    f"Subscription: {sub_result.subscription_name} "
                    f"({sub_result.subscription_id})"
                )
            )
            if sub_result.error:
                lines.append(f"{Fore.RED}  ERROR: {sub_result.error}{Style.RESET_ALL}")
                continue
            s = sub_result.summary
            lines.append(
                f"  Resources: {s.total_resources} | "
                f"RG: {s.total_resource_groups} | "
                f"Locations: {s.total_locations}"
            )
            if sub_result.resources:
                lines.append(self._resource_table(sub_result.resources))
        return "\n".join(lines)

    def _markdown_multi(self, result: MultiSubscriptionScanResult) -> str:
        lines: list[str] = []
        lines.append("# Azure Infrastructure — Multi-Subscription Scan Report")
        lines.append("")
        lines.append(f"- **Scanned at:** {result.scanned_at}")
        lines.append(f"- **Duration:** {result.duration_seconds:.2f}s")
        lines.append(f"- **Subscriptions:** {result.subscription_count}")
        lines.append(f"- **Successful:** {result.successful_subscriptions}")
        lines.append(f"- **Failed:** {result.failed_subscriptions}")
        lines.append(f"- **Total resources:** {result.total_resources}")
        lines.append("")
        for sub_result in result.results:
            lines.append(f"## {sub_result.subscription_name} " f"(`{sub_result.subscription_id}`)")
            lines.append("")
            if sub_result.error:
                lines.append(f"❌ ERROR: {sub_result.error}")
                lines.append("")
                continue
            s = sub_result.summary
            lines.append(f"- Resources: {s.total_resources}")
            lines.append(f"- Resource groups: {s.total_resource_groups}")
            lines.append(f"- Locations: {s.total_locations}")
            lines.append("")
            if sub_result.resources:
                lines.append(
                    "| Name | Type | Resource Group | " "Location | Provisioning State | Tags |"
                )
                lines.append(
                    "|------|------|----------------|" "----------|--------------------|------|"
                )
                for r in sub_result.resources:
                    tag_str = ", ".join(f"{k}={v}" for k, v in r.tags.items()) or "—"
                    lines.append(
                        f"| {r.name} | {r.type} | {r.resource_group} | "
                        f"{r.location} | "
                        f"{r.provisioning_state or '—'} | {tag_str} |"
                    )
                lines.append("")
        return "\n".join(lines)

    def _summary_multi(self, result: MultiSubscriptionScanResult) -> str:
        lines: list[str] = []
        lines.append(f"Subscriptions scanned : {result.subscription_count}")
        lines.append(f"Successful            : {result.successful_subscriptions}")
        lines.append(f"Failed                : {result.failed_subscriptions}")
        lines.append(f"Total resources       : {result.total_resources}")
        lines.append(f"Duration              : {result.duration_seconds:.2f}s")
        for sub_result in result.results:
            status = "OK" if sub_result.error is None else f"ERROR — {sub_result.error}"
            lines.append(
                f"  {sub_result.subscription_name}: "
                f"{sub_result.resource_count} resources ({status})"
            )
        return "\n".join(lines)

    def _json_multi(self, result: MultiSubscriptionScanResult) -> str:
        return json.dumps(result.to_dict(), indent=2, sort_keys=False)

    # ------------------------------------------------------------------ #
    # Shared UI helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _header(text: str) -> str:
        border = "=" * len(text)
        return f"{border}\n{text}\n{border}"

    @staticmethod
    def _section(text: str) -> str:
        return f"\n--- {text} ---"

    @staticmethod
    def _resource_table(resources: list[Resource]) -> str:
        if tabulate is None:
            # Fallback plain table
            lines = ["| Name | Type | Resource Group | Location | State | Tags |"]
            lines.append("|------|------|----------------|----------|-------|------|")
            for r in resources:
                tag_str = ", ".join(f"{k}={v}" for k, v in r.tags.items()) or "—"
                lines.append(
                    f"| {r.name} | {r.type} | {r.resource_group} | {r.location} | "
                    f"{r.provisioning_state or '—'} | {tag_str} |"
                )
            return "\n".join(lines)

        rows = []
        for r in resources:
            tag_str = ", ".join(f"{k}={v}" for k, v in r.tags.items()) or "—"
            rows.append(
                [
                    r.name,
                    r.type,
                    r.resource_group,
                    r.location,
                    r.provisioning_state or "—",
                    tag_str,
                ]
            )
        return tabulate(
            rows,
            headers=["Name", "Type", "Resource Group", "Location", "State", "Tags"],
            tablefmt="github",
        )
