"""Configuration management for infra-reader.

Supports loading configuration from:
1. A YAML config file (default: ~/.infra-reader/config.yaml or $AIR_CONFIG)
2. Environment variables prefixed with AIR_
3. Sensible defaults

All values are validated on load.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import yaml

from infra_reader.exceptions import ConfigurationError

DEFAULT_CONFIG_DIR = Path.home() / ".infra-reader"
DEFAULT_CONFIG_FILE = DEFAULT_CONFIG_DIR / "config.yaml"
DEFAULT_CACHE_DIR = DEFAULT_CONFIG_DIR / "cache"
DEFAULT_CACHE_TTL_SECONDS = 300  # 5 minutes
DEFAULT_OUTPUT_FORMAT = "table"
DEFAULT_OUTPUT_DIR = Path.cwd() / "infra-export"


@dataclass(slots=True)
class Config:
    """Runtime configuration for the infrastructure reader."""

    config_file: Path = DEFAULT_CONFIG_FILE
    cache_dir: Path = DEFAULT_CACHE_DIR
    cache_ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS
    disable_cache: bool = False
    default_output_format: str = DEFAULT_OUTPUT_FORMAT
    default_output_dir: Path = DEFAULT_OUTPUT_DIR
    azure_cli_path: str = "az"
    default_subscription: str | None = None
    include_deprecated_resources: bool = False
    max_retries: int = 3
    request_timeout_seconds: int = 120
    log_level: str = "INFO"
    log_file: Path | None = None
    color_output: bool = True

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for key in ("config_file", "cache_dir", "default_output_dir", "log_file"):
            value = data.get(key)
            data[key] = str(value) if value is not None else None
        return data

    @classmethod
    def load(cls, config_file: str | Path | None = None) -> "Config":
        """Load configuration from file, environment, and defaults.

        Priority (highest to lowest):
        1. Explicit config_file argument
        2. AIR_CONFIG environment variable
        3. ~/.infra-reader/config.yaml
        4. Environment variables (AIR_*)
        5. Defaults
        """
        cfg_path: Path | None = None
        if config_file is not None:
            cfg_path = Path(config_file)
        elif os.environ.get("AIR_CONFIG"):
            cfg_path = Path(os.environ["AIR_CONFIG"])
        elif DEFAULT_CONFIG_FILE.exists():
            cfg_path = DEFAULT_CONFIG_FILE

        data: dict[str, Any] = {}
        if cfg_path is not None and cfg_path.exists():
            try:
                with open(cfg_path, encoding="utf-8") as fh:
                    loaded = yaml.safe_load(fh) or {}
                if not isinstance(loaded, dict):
                    raise ConfigurationError(
                        f"Config file {cfg_path} must contain a YAML mapping",
                        hint="Ensure the file uses key: value pairs at the top level.",
                    )
                data = loaded
            except yaml.YAMLError as exc:
                raise ConfigurationError(
                    f"Failed to parse config file {cfg_path}: {exc}",
                    hint="Check YAML syntax (indentation, colons, quotes).",
                ) from exc
            except OSError as exc:
                raise ConfigurationError(
                    f"Cannot read config file {cfg_path}: {exc}",
                    hint="Check file permissions and path.",
                ) from exc

        # Overlay environment variables (AIR_ prefix)
        env_overlay = _env_overlay()
        data = {**data, **env_overlay}

        return cls._from_dict(data, config_file=cfg_path or DEFAULT_CONFIG_FILE)

    @classmethod
    def _from_dict(cls, data: dict[str, Any], config_file: Path) -> "Config":
        path_fields = {
            "config_file": config_file,
            "cache_dir": DEFAULT_CACHE_DIR,
            "default_output_dir": DEFAULT_OUTPUT_DIR,
        }
        for key, default in path_fields.items():
            raw = data.get(key)
            path_fields[key] = Path(raw) if raw is not None else default

        log_file_raw = data.get("log_file")
        log_file = Path(log_file_raw) if log_file_raw is not None else None

        return cls(
            config_file=path_fields["config_file"],
            cache_dir=path_fields["cache_dir"],
            cache_ttl_seconds=int(data.get("cache_ttl_seconds", DEFAULT_CACHE_TTL_SECONDS)),
            disable_cache=bool(data.get("disable_cache", False)),
            default_output_format=str(data.get("default_output_format", DEFAULT_OUTPUT_FORMAT)),
            default_output_dir=path_fields["default_output_dir"],
            azure_cli_path=str(data.get("azure_cli_path", "az")),
            default_subscription=data.get("default_subscription"),
            include_deprecated_resources=bool(data.get("include_deprecated_resources", False)),
            max_retries=int(data.get("max_retries", 3)),
            request_timeout_seconds=int(data.get("request_timeout_seconds", 120)),
            log_level=str(data.get("log_level", "INFO")).upper(),
            log_file=log_file,
            color_output=bool(data.get("color_output", True)),
        )

    def save(self, config_file: str | Path | None = None) -> None:
        """Persist current configuration to a YAML file."""
        target = Path(config_file) if config_file else self.config_file
        target.parent.mkdir(parents=True, exist_ok=True)
        data = self.to_dict()
        data.pop("config_file", None)
        try:
            with open(target, "w", encoding="utf-8") as fh:
                yaml.safe_dump(data, fh, sort_keys=False, default_flow_style=False)
        except OSError as exc:
            raise ConfigurationError(
                f"Cannot write config file {target}: {exc}",
                hint="Check directory permissions and disk space.",
            ) from exc


def _env_overlay() -> dict[str, Any]:
    """Extract AIR_* environment variables into config keys."""
    mapping = {
        "AIR_CACHE_TTL_SECONDS": ("cache_ttl_seconds", int),
        "AIR_DISABLE_CACHE": ("disable_cache", lambda v: v.lower() in ("1", "true", "yes", "on")),
        "AIR_DEFAULT_OUTPUT_FORMAT": ("default_output_format", str),
        "AIR_DEFAULT_OUTPUT_DIR": ("default_output_dir", str),
        "AIR_AZURE_CLI_PATH": ("azure_cli_path", str),
        "AIR_DEFAULT_SUBSCRIPTION": ("default_subscription", str),
        "AIR_INCLUDE_DEPRECATED_RESOURCES": (
            "include_deprecated_resources",
            lambda v: v.lower() in ("1", "true", "yes", "on"),
        ),
        "AIR_MAX_RETRIES": ("max_retries", int),
        "AIR_REQUEST_TIMEOUT_SECONDS": ("request_timeout_seconds", int),
        "AIR_LOG_LEVEL": ("log_level", str),
        "AIR_LOG_FILE": ("log_file", str),
        "AIR_COLOR_OUTPUT": ("color_output", lambda v: v.lower() in ("1", "true", "yes", "on")),
    }
    overlay: dict[str, Any] = {}
    for env_var, (key, cast) in mapping.items():
        raw = os.environ.get(env_var)
        if raw is not None:
            try:
                overlay[key] = cast(raw)
            except (ValueError, TypeError) as exc:
                raise ConfigurationError(
                    f"Invalid value for {env_var}={raw!r}: {exc}",
                    hint=f"Set {env_var} to a value accepted by {cast.__name__}.",
                ) from exc
    return overlay
