# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

"""Tests for the IBM Data Reporter Operator (DRO) collector."""

from unittest.mock import MagicMock, patch

from mas.cli.must_gather.collection_plan import CollectionPlan
from mas.cli.must_gather.dependencies import dro


def _taskArgs(plan: CollectionPlan) -> list:
    """Return the argument tuples of every task in the plan.

    Args:
        plan (CollectionPlan): Plan to inspect

    Returns:
        list: List of (namespace, apiVersion, kind) tuples for resource collection tasks
    """
    return [(t[2], t[3], t[4]) for g in plan.groups for t in g.tasks if len(t) > 4 and t[1].__name__ == "collectResources"]


def test_discoverDRONamespaces_uses_custom_resources():
    """Test that DRO namespaces are discovered from DataReporterConfig/MarketplaceConfig.

    GIVEN DataReporterConfig exists in a non-default namespace
    WHEN _discoverDRONamespaces is called
    THEN that namespace is returned and the default namespace is not checked.
    """
    with (
        patch.object(dro, "discoverNamespacesFromCR", side_effect=[{"my-dro"}, set()]),
        patch.object(dro, "checkNamespaceExists") as mockCheck,
    ):
        result = dro._discoverDRONamespaces(MagicMock())

    assert result == {"my-dro"}, f"Expected namespace from custom resource, got: {result}"
    mockCheck.assert_not_called()


def test_discoverDRONamespaces_falls_back_to_default_namespace():
    """Test that the default namespace is used when no DRO custom resources are found.

    GIVEN no DRO custom resources but the redhat-marketplace namespace exists
    WHEN _discoverDRONamespaces is called
    THEN redhat-marketplace is returned.
    """
    with patch.object(dro, "discoverNamespacesFromCR", return_value=set()), patch.object(dro, "checkNamespaceExists", return_value=True):
        result = dro._discoverDRONamespaces(MagicMock())

    assert result == {"redhat-marketplace"}, f"Expected default DRO namespace, got: {result}"


def test_discoverDRONamespaces_returns_empty_when_dro_not_installed():
    """Test that nothing is discovered when DRO is not installed.

    GIVEN no DRO custom resources and no redhat-marketplace namespace
    WHEN _discoverDRONamespaces is called
    THEN an empty set is returned.
    """
    with patch.object(dro, "discoverNamespacesFromCR", return_value=set()), patch.object(dro, "checkNamespaceExists", return_value=False):
        result = dro._discoverDRONamespaces(MagicMock())

    assert result == set(), f"Expected empty set when DRO is absent, got: {result}"


def test_addDROToCollectionPlan_adds_group_with_csv_and_dro_resources():
    """Test that a DRO group collects namespace resources, DRO CRs and CSVs.

    GIVEN DRO is installed in redhat-marketplace
    WHEN addDROToCollectionPlan is called
    THEN one group is added collecting pods, secrets, configmaps, routes, subscriptions, CSVs and DRO CRs.
    """
    plan = CollectionPlan()
    with patch.object(dro, "_discoverDRONamespaces", return_value={"redhat-marketplace"}):
        dro.addDROToCollectionPlan(plan=plan, dynClient=MagicMock(), outputDir="/tmp/output", noLogs=False, ibmCRDs=[])

    assert plan.total_groups == 1, f"Expected one DRO group, got {plan.total_groups}"
    kinds = {kind for ns, _, kind in _taskArgs(plan) if ns == "redhat-marketplace"}
    expected = {"ConfigMap", "Route", "Subscription", "ClusterServiceVersion", "DataReporterConfig", "MarketplaceConfig", "MeterBase"}
    assert expected <= kinds, f"Missing DRO resource kinds: {expected - kinds}"
    taskNames = [t[0] for g in plan.groups for t in g.tasks]
    assert "secrets" in taskNames, "Secrets collection task should be planned for the DRO namespace"


def test_addDROToCollectionPlan_adds_nothing_when_dro_not_installed():
    """Test that no group is added when DRO is not installed.

    GIVEN no DRO namespaces are discovered
    WHEN addDROToCollectionPlan is called
    THEN the plan is empty.
    """
    plan = CollectionPlan()
    with patch.object(dro, "_discoverDRONamespaces", return_value=set()):
        dro.addDROToCollectionPlan(plan=plan, dynClient=MagicMock(), outputDir="/tmp/output", noLogs=False, ibmCRDs=[])

    assert plan.total_groups == 0, f"Expected no groups, got {plan.total_groups}"
