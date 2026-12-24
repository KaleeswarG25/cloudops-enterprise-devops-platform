"""Unit tests for infra_reader.models."""

from infra_reader.models import (
    MultiSubscriptionScanResult,
    Resource,
    ResourceSummary,
    ScanResult,
)


def test_resource_to_dict_and_back():
    r = Resource(
        id="/sub/123/rg/foo",
        name="vm1",
        type="Microsoft.Compute/virtualMachines",
        resource_group="rg",
        subscription_id="sub",
        subscription_name="sub-name",
        location="eastus",
        tags={"Env": "prod"},
    )
    data = r.to_dict()
    assert data["id"] == r.id
    assert data["tags"] == {"Env": "prod"}
    r2 = Resource.from_dict(data)
    assert r2 == r
    assert r2.provider_namespace == "Microsoft.Compute"


def test_resource_provider_namespace_no_slash():
    r = Resource(
        id="x",
        name="n",
        type="StorageAccount",
        resource_group="rg",
        subscription_id="s",
        subscription_name="sn",
        location="eastus",
    )
    assert r.provider_namespace == "StorageAccount"


def test_summary_counts():
    s = ResourceSummary()
    s.total_resources = 3
    s.resources_by_type["Microsoft.Compute/virtualMachines"] = 2
    s.resources_by_type["Microsoft.Storage/storageAccounts"] = 1
    assert s.resources_by_type["Microsoft.Compute/virtualMachines"] == 2


def test_scan_result_to_dict():
    r = Resource(
        id="i",
        name="n",
        type="t",
        resource_group="rg",
        subscription_id="s",
        subscription_name="sn",
        location="eastus",
    )
    result = ScanResult(
        subscription_id="s",
        subscription_name="sn",
        resources=[r],
        duration_seconds=1.5,
    )
    data = result.to_dict()
    assert data["subscription_id"] == "s"
    assert data["resource_count"] == 1
    assert len(data["resources"]) == 1
    assert data["duration_seconds"] == 1.5
    result2 = ScanResult.from_dict(data)
    assert result2.resource_count == 1


def test_multi_result_properties():
    ok = ScanResult(subscription_id="a", subscription_name="a", error=None)
    bad = ScanResult(subscription_id="b", subscription_name="b", error="boom")
    multi = MultiSubscriptionScanResult(results=[ok, bad])
    assert multi.subscription_count == 2
    assert multi.successful_subscriptions == 1
    assert multi.failed_subscriptions == 1
    assert multi.total_resources == 0
