# CONTRIBUTING

Thank you for considering contributing to infra-reader! This is a
production-grade golden project — please keep contributions clean, typed,
and tested.

## Getting Started

1. Fork the repository and create a feature branch from `main`.
2. Install the package in editable mode with dev dependencies:

   ```bash
   pip install -e ".[dev]"
   ```

3. Run the test suite:

   ```bash
   pytest
   ```

4. Format and lint your changes:

   ```bash
   black .
   flake8 .
   mypy src/infra_reader
   ```

## Pull Request Guidelines

- Keep PRs focused on a single concern.
- Add or update tests for any new behavior.
- Update the README and CHANGELOG when user-facing behavior changes.
- All data and examples must remain synthetic — no real credentials or resources.

## Code Style

- Python 3.9+ with type hints on all public functions.
- Black formatting, flake8 linting, mypy strict checking.
- Docstrings in Google/NumPy style for public APIs.
