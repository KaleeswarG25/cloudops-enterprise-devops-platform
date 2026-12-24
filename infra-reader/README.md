# infra-reader

Production-grade Azure infrastructure reader plugin: discover, enumerate,
manage, and export all Azure resources across subscriptions using the Azure
CLI. No Azure SDK required.

## Install

```bash
pip install -e ./infra-reader
# or
pip install infra-reader
```

## Quick start

```bash
# Verify the Azure CLI is installed and authenticated
infra-reader verify

# List accessible subscriptions
infra-reader subscriptions

# Scan one subscription (table output)
infra-reader scan

# Scan one subscription as JSON
infra-reader scan --subscription <SUB_ID> --format json

# Scan all subscriptions as Markdown, writing to a file
infra-reader scan --all --format markdown --output report.md

# Check tag compliance
infra-reader compliance --required-tag Env=prod --required-tag Owner=devops

# Manage tags on a resource
infra-reader tags /subscriptions/.../resourceGroups/rg/providers/.../vm \
    --add Env=prod Owner=team

# Clear the local scan cache
infra-reader cache clear
```

## Configuration

Configuration is loaded from (highest to lowest priority):

1. `--config <path>` argument
2. `AIR_CONFIG` environment variable
3. `~/.infra-reader/config.yaml`
4. `AIR_*` environment variables
5. Sensible defaults

Create `~/.infra-reader/config.yaml`:

```yaml
default_output_format: json
default_output_dir: ./infra-export
cache_ttl_seconds: 300
log_level: INFO
color_output: true
```

## Commands

| Command | Purpose |
|---------|---------|
| `verify` | Verify Azure CLI install and authentication |
| `subscriptions` | List accessible subscriptions |
| `scan` | Scan Azure resources (one or all subscriptions) |
| `tags` | Add / remove / replace tags on a resource |
| `compliance` | Check resources against required tags |
| `cache` | Manage the local scan cache |

## Output formats

`json`, `csv`, `table` (default), `markdown`, `summary`.

## Development

```bash
pip install -e ".[dev]"
pytest
black --check .
flake8 .
mypy src
```

## License

MIT
