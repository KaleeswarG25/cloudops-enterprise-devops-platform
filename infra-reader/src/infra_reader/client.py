"""Azure CLI client wrapper.

This module wraps the Azure CLI (`az`) to authenticate and enumerate
subscriptions and resources without storing any credentials. All calls
delegate to `az` and parse JSON output, keeping dependency footprint
minimal (no Azure SDK required).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

from infra_reader.exceptions import (
    AuthenticationError,
    AzureCliError,
    ResourceNotFoundError,
)

AZ_LOGIN_HELP = (
    "Run `az login` to authenticate, or `az login --tenant <TENANT_ID>` " "for a specific tenant."
)


class AzureClient:
    """Thin wrapper around the Azure CLI for read-only infrastructure queries.

    Parameters
    ----------
    cli_path:
        Path or name of the `az` executable (default: ``"az"`` from PATH).
    request_timeout_seconds:
        Timeout in seconds for each `az` invocation.
    max_retries:
        Number of retries for transient CLI failures.
    """

    def __init__(
        self,
        cli_path: str = "az",
        request_timeout_seconds: int = 120,
        max_retries: int = 3,
    ) -> None:
        self.cli_path = cli_path
        self.request_timeout_seconds = request_timeout_seconds
        self.max_retries = max_retries
        self._cli_verified = False

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def verify_cli(self) -> None:
        """Ensure the Azure CLI is installed and authenticated.

        Raises
        ------
        AzureCliError
            If the `az` binary is not found on PATH.
        AuthenticationError
            If the user is not logged in (`az account show` fails).
        """
        self._ensure_cli_installed()
        self._ensure_authenticated()
        self._cli_verified = True

    def list_subscriptions(self) -> list[dict[str, Any]]:
        """Return all accessible subscriptions as a list of dicts.

        Each dict contains at least ``id``, ``name``, ``state``, and
        ``isDefault``.
        """
        self._require_verified()
        result = self._run(["account", "list", "--output", "json"])
        try:
            subscriptions = json.loads(result)
        except json.JSONDecodeError as exc:
            raise AzureCliError(
                f"Failed to parse subscription list: {exc}",
                command="az account list",
                hint="Ensure `az account list` returns valid JSON.",
            ) from exc
        if not isinstance(subscriptions, list):
            raise AzureCliError(
                "Unexpected response from `az account list`: expected a JSON array",
                command="az account list",
            )
        return subscriptions

    def get_default_subscription(self) -> dict[str, Any] | None:
        """Return the default subscription dict, or ``None`` if unset."""
        subs = self.list_subscriptions()
        for sub in subs:
            if sub.get("isDefault"):
                return sub
        return None

    def set_subscription(self, subscription_id: str) -> None:
        """Set the active Azure CLI subscription context."""
        self._require_verified()
        self._run(["account", "set", "--subscription", subscription_id])

    def list_resources(
        self,
        subscription_id: str | None = None,
        resource_group: str | None = None,
        resource_type: str | None = None,
        tag: str | None = None,
    ) -> list[dict[str, Any]]:
        """List Azure resources with optional filters.

        Parameters
        ----------
        subscription_id:
            Limit to a specific subscription.
        resource_group:
            Limit to a specific resource group.
        resource_type:
            Limit to a specific resource type
            (e.g. ``Microsoft.Compute/virtualMachines``).
        tag:
            Filter by tag in ``key=value`` form.

        Returns
        -------
        list of resource dicts from `az resource list`.
        """
        self._require_verified()
        cmd = ["resource", "list", "--output", "json"]
        if subscription_id:
            cmd.extend(["--subscription", subscription_id])
        if resource_group:
            cmd.extend(["--resource-group", resource_group])
        if resource_type:
            cmd.extend(["--resource-type", resource_type])
        if tag:
            cmd.extend(["--tag", tag])

        result = self._run(cmd)
        try:
            resources = json.loads(result)
        except json.JSONDecodeError as exc:
            raise AzureCliError(
                f"Failed to parse resource list: {exc}",
                command="az resource list",
                hint="Ensure the subscription is accessible and `az resource list` returns JSON.",
            ) from exc
        if not isinstance(resources, list):
            return []
        return resources

    def get_resource(self, resource_id: str) -> dict[str, Any]:
        """Fetch a single resource by its full ARM ID."""
        self._require_verified()
        result = self._run(["resource", "show", "--ids", resource_id, "--output", "json"])
        try:
            resource = json.loads(result)
        except json.JSONDecodeError as exc:
            raise AzureCliError(
                f"Failed to parse resource show for {resource_id}: {exc}",
                command="az resource show",
            ) from exc
        if not isinstance(resource, dict):
            raise ResourceNotFoundError(
                f"Resource not found or unexpected response: {resource_id}",
                hint="Verify the resource ID exists in the current subscription.",
            )
        return resource

    def list_resource_groups(self, subscription_id: str | None = None) -> list[dict[str, Any]]:
        """List resource groups in a subscription (or all if not set)."""
        self._require_verified()
        cmd = ["group", "list", "--output", "json"]
        if subscription_id:
            cmd.extend(["--subscription", subscription_id])
        result = self._run(cmd)
        try:
            groups = json.loads(result)
        except json.JSONDecodeError as exc:
            raise AzureCliError(
                f"Failed to parse resource group list: {exc}",
                command="az group list",
            ) from exc
        if not isinstance(groups, list):
            return []
        return groups

    def list_locations(self) -> list[dict[str, Any]]:
        """List available Azure locations."""
        self._require_verified()
        result = self._run(["account", "list-locations", "--output", "json"])
        try:
            locations = json.loads(result)
        except json.JSONDecodeError as exc:
            raise AzureCliError(
                f"Failed to parse locations list: {exc}",
                command="az account list-locations",
            ) from exc
        if not isinstance(locations, list):
            return []
        return locations

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _ensure_cli_installed(self) -> None:
        if not shutil.which(self.cli_path):
            raise AzureCliError(
                f"Azure CLI not found: '{self.cli_path}' is not on PATH",
                hint=(
                    "Install the Azure CLI: "
                    "https://learn.microsoft.com/cli/azure/install-azure-cli"
                ),
            )

    def _ensure_authenticated(self) -> None:
        try:
            self._run(["account", "show", "--output", "json"])
        except AzureCliError as exc:
            raise AuthenticationError(
                "Not authenticated with Azure CLI. Run `az login`.",
                hint=AZ_LOGIN_HELP,
            ) from exc

    def _require_verified(self) -> None:
        if not self._cli_verified:
            self.verify_cli()

    def _run(self, args: list[str]) -> str:
        """Run an `az` command and return stdout as a string.

        Retries on transient failures up to ``max_retries`` times.
        """
        full_cmd = [self.cli_path, *args]
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                completed = subprocess.run(
                    full_cmd,
                    capture_output=True,
                    text=True,
                    timeout=self.request_timeout_seconds,
                    check=False,
                )
            except FileNotFoundError as exc:
                raise AzureCliError(
                    f"Azure CLI executable not found: {self.cli_path}",
                    command=" ".join(full_cmd),
                    hint="Install Azure CLI or set AIR_AZURE_CLI_PATH.",
                ) from exc
            except subprocess.TimeoutExpired as exc:
                last_error = exc
                if attempt == self.max_retries:
                    raise AzureCliError(
                        f"Command timed out after {self.request_timeout_seconds}s",
                        command=" ".join(full_cmd),
                        hint="Increase AIR_REQUEST_TIMEOUT_SECONDS or retry later.",
                    ) from exc
                continue
            except OSError as exc:
                raise AzureCliError(
                    f"Failed to execute Azure CLI: {exc}",
                    command=" ".join(full_cmd),
                ) from exc

            if completed.returncode == 0:
                return completed.stdout

            stderr = completed.stderr.strip()
            last_error = AzureCliError(
                f"`az {' '.join(args)}` exited with code {completed.returncode}",
                command=" ".join(full_cmd),
                hint=self._hint_for_stderr(stderr),
            )
            # Don't retry authentication or "not found" errors
            retry_tokens = ("please run az login", "not found", "invalid")
            if any(token in stderr.lower() for token in retry_tokens):
                break
        raise last_error or AzureCliError(
            "Azure CLI command failed with no error output",
            command=" ".join(full_cmd),
        )

    @staticmethod
    def _hint_for_stderr(stderr: str) -> str:
        lower = stderr.lower()
        if "please run az login" in lower:
            return "Run `az login` to authenticate."
        if "subscription not found" in lower:
            return "Verify the subscription ID and your access to it."
        if "resource group not found" in lower:
            return "Verify the resource group name and subscription."
        if "invalid api version" in lower:
            return "Upgrade the Azure CLI: `az upgrade`."
        return "Check the error message above and retry."
