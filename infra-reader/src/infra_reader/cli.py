"""Command-line interface for infra-reader.

Provides subcommands to verify the Azure CLI, list subscriptions, scan
Azure resources across subscriptions, manage resource tags, check tag
compliance, and export scan results in multiple formats.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from infra_reader.cache import Cache
from infra_reader.client import AzureClient
from infra_reader.collector import ResourceCollector
from infra_reader.config import Config
from infra_reader.formatter import Formatter, SUPPORTED_FORMATS
from infra_reader.logging import setup_logging
from infra_reader.management import ResourceManager


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="infra-reader",
        description=(
            "Azure infrastructure reader: discover, enumerate, and manage " "Azure resources."
        ),
    )
    parser.add_argument(
        "--config",
        default=None,
        help=("Path to YAML config file (default: ~/.infra-reader/config.yaml " "or $AIR_CONFIG)"),
    )
    parser.add_argument(
        "--format",
        dest="fmt",
        default=None,
        choices=sorted(SUPPORTED_FORMATS),
        help="Output format (default: table)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Write formatted output to this file instead of stdout",
    )
    parser.add_argument(
        "--log-level",
        default=None,
        help="Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        default=False,
        help="Disable colored console output",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("verify", help="Verify Azure CLI is installed and authenticated")
    sub.add_parser("subscriptions", help="List accessible subscriptions")

    scan = sub.add_parser("scan", help="Scan Azure resources")
    scan.add_argument("--subscription", default=None, help="Target subscription ID")
    scan.add_argument("--resource-group", default=None, help="Filter by resource group")
    scan.add_argument("--resource-type", default=None, help="Filter by resource type")
    scan.add_argument("--tag", default=None, help="Filter by tag in key=value form")
    scan.add_argument(
        "--all",
        action="store_true",
        help="Scan all accessible subscriptions instead of one",
    )
    scan.add_argument(
        "--no-cache",
        action="store_true",
        default=False,
        help="Bypass the local cache for this scan",
    )

    tags = sub.add_parser("tags", help="Manage resource tags")
    tags.add_argument("resource_id", help="Full ARM resource ID")
    tag_op = tags.add_mutually_exclusive_group(required=True)
    tag_op.add_argument("--add", nargs="+", metavar="KEY=VALUE", help="Add/overwrite tags")
    tag_op.add_argument("--remove", nargs="+", metavar="KEY", help="Remove tags by key")
    tag_op.add_argument("--set", nargs="+", metavar="KEY=VALUE", help="Replace all tags")
    tags.add_argument("--subscription", default=None, help="Target subscription ID")

    compliance = sub.add_parser("compliance", help="Check resources against required tags")
    compliance.add_argument(
        "--required-tag",
        nargs="+",
        metavar="KEY=VALUE",
        required=True,
        help="Required tag key=value pairs",
    )
    compliance.add_argument("--subscription", default=None)
    compliance.add_argument("--resource-group", default=None)

    cache = sub.add_parser("cache", help="Manage the local scan cache")
    cache.add_argument("action", choices=["clear", "info"], help="Cache action")
    cache.add_argument("--subscription", default=None, help="Subscription ID to clear")

    return parser


def _parse_tags(pairs: list[str] | None) -> dict[str, str]:
    tags: dict[str, str] = {}
    for pair in pairs or []:
        if "=" not in pair:
            raise ValueError(f"Invalid tag '{pair}': expected KEY=VALUE")
        k, v = pair.split("=", 1)
        if not k:
            raise ValueError(f"Invalid tag '{pair}': empty key")
        tags[k] = v
    return tags


def _write_output(content: str, output: str | None) -> None:
    if output:
        Path(output).write_text(content, encoding="utf-8")
        print(f"Wrote output to {output}")
    else:
        print(content)


def _format_dict(data: dict[str, Any], fmt: str) -> str:
    if fmt == "json":
        import json

        return json.dumps(data, indent=2)
        if fmt == "table":
            try:
                from tabulate import tabulate  # type: ignore[import-untyped]

                return tabulate(  # type: ignore[no-any-return]
                    [data], headers="keys", tablefmt="github"
                )
            except ImportError:
                lines = [f"{k}: {v}" for k, v in data.items()]
                return "\n".join(lines)
    if fmt == "csv":
        import csv
        import io

        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=list(data.keys()))
        writer.writeheader()
        writer.writerow(data)
        return buf.getvalue()
    return str(data)


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    config = Config.load(args.config)
    if args.log_level:
        config.log_level = args.log_level
    if args.no_color:
        config.color_output = False
    setup_logging(
        level=config.log_level,
        log_file=config.log_file,
        color_output=config.color_output,
    )

    fmt = args.fmt or config.default_output_format
    if fmt not in SUPPORTED_FORMATS:
        print(
            f"Error: unsupported format '{fmt}'. Use one of {sorted(SUPPORTED_FORMATS)}",
            file=sys.stderr,
        )
        return 2
    formatter = Formatter(color_output=config.color_output)

    try:
        client = AzureClient(
            cli_path=config.azure_cli_path,
            request_timeout_seconds=config.request_timeout_seconds,
            max_retries=config.max_retries,
        )
        client.verify_cli()
        if config.default_subscription:
            client.set_subscription(config.default_subscription)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    collector = ResourceCollector(client, config)
    manager = ResourceManager(client, collector)

    try:
        if args.command == "verify":
            print("Azure CLI verified and authenticated.")
            return 0

        if args.command == "subscriptions":
            subs = client.list_subscriptions()
            if not subs:
                print("No subscriptions found.")
                return 0
            rows = [[s.get("id", ""), s.get("name", ""), s.get("state", "")] for s in subs]
            try:
                from tabulate import tabulate  # type: ignore[import-untyped]

                table = tabulate(  # type: ignore[no-any-return]
                    rows, headers=["ID", "Name", "State"], tablefmt="github"
                )
                print(table)
            except ImportError:
                for s in subs:
                    print(f"{s.get('id')}  {s.get('name')}  {s.get('state')}")
            return 0

        if args.command == "scan":
            if getattr(args, "all", False):
                multi_result = collector.scan_all_subscriptions(
                    resource_group=getattr(args, "resource_group", None),
                    resource_type=getattr(args, "resource_type", None),
                    tag=getattr(args, "tag", None),
                )
                out = formatter.format_multi(multi_result, fmt)
                _write_output(out, args.output)
                return 0

            cache = Cache(config.cache_dir, config.cache_ttl_seconds, enabled=not args.no_cache)
            sub = args.subscription or config.default_subscription
            cached = cache.get(sub) if sub else None
            if cached is not None:
                scan_result = cached
            else:
                scan_result = collector.scan_subscription(
                    subscription_id=sub,
                    resource_group=getattr(args, "resource_group", None),
                    resource_type=getattr(args, "resource_type", None),
                    tag=getattr(args, "tag", None),
                )
                if sub and scan_result.error is None:
                    cache.set(sub, scan_result)
            out = formatter.format_result(scan_result, fmt)
            _write_output(out, args.output)
            return 0

        if args.command == "tags":
            add_pairs = getattr(args, "add", None)
            set_pairs = getattr(args, "set", None)
            remove_keys = getattr(args, "remove", None)
            if remove_keys is not None:
                result = manager.remove_tags(args.resource_id, remove_keys, args.subscription)
            elif add_pairs is not None:
                tags = _parse_tags(add_pairs)
                result = manager.add_tags(args.resource_id, tags, args.subscription)
            else:
                tags = _parse_tags(set_pairs)
                result = manager.set_tags(args.resource_id, tags, args.subscription)
            _write_output(_format_dict(result, fmt), args.output)
            return 0

        if args.command == "compliance":
            required = _parse_tags(args.required_tag)
            result = manager.check_compliance(
                required_tags=required,
                subscription_id=args.subscription,
                resource_group=args.resource_group,
            )
            _write_output(_format_dict(result, fmt), args.output)
            return 0

        if args.command == "cache":
            cache = Cache(config.cache_dir, config.cache_ttl_seconds, enabled=True)
            if args.action == "clear":
                cache.clear(args.subscription)
                print("Cache cleared.")
            elif args.action == "info":
                print(f"Cache dir: {config.cache_dir}")
                print(f"TTL seconds: {config.cache_ttl_seconds}")
                print(f"Enabled: {cache.enabled}")
            return 0

        parser.print_help()
        return 2
    except Exception as exc:  # pragma: no cover - CLI boundary
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
