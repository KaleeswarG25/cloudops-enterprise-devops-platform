# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-21

### Added
- Initial release of infra-reader golden project
- Azure CLI-based authentication (no secrets stored)
- Multi-subscription resource discovery and enumeration
- Resource grouping by resource group, type, location, and tags
- Multiple output formats: JSON, CSV, Markdown, rich table
- Local caching with TTL for fast repeated reads
- Structured logging with configurable levels
- Comprehensive CLI with subcommands: scan, export, manage, config, version
- Custom exception hierarchy with actionable error messages
- Tag management (add / remove / set) and compliance checking
- Full test suite with pytest
- Production-ready packaging (pyproject.toml, typing, lint config)
- Dockerfile and docker-compose (non-root, read-only rootfs)
- GitHub Actions CI and Azure Pipelines integration
