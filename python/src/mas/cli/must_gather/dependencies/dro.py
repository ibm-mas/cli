# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

"""IBM Data Reporter Operator dependency collector."""

import logging
from typing import Set

from kubernetes.dynamic import DynamicClient

from mas.cli.must_gather.common.task_generation import generateNamespaceCollectionTasks
from .utils import checkNamespaceExists, discoverNamespacesFromCR

logger = logging.getLogger(__name__)

# Namespace DRO is installed into by default, used when no DRO custom resources can be found
DEFAULT_DRO_NAMESPACE = "redhat-marketplace"

# Custom resources used to discover the DRO namespace (apiVersion, kind)
DRO_DISCOVERY_RESOURCES = [
    ("marketplace.redhat.com/v1alpha1", "DataReporterConfig"),
    ("marketplace.redhat.com/v1alpha1", "MarketplaceConfig"),
]

# DRO-specific custom resources to collect (apiVersion, kind)
DRO_RESOURCES = DRO_DISCOVERY_RESOURCES + [
    ("marketplace.redhat.com/v1alpha1", "MeterReport"),
    ("marketplace.redhat.com/v1beta1", "MeterBase"),
    ("marketplace.redhat.com/v1alpha1", "RazeeDeployment"),
    ("marketplace.redhat.com/v1beta1", "MeterDefinition"),
    ("operators.coreos.com/v1alpha1", "ClusterServiceVersion"),
]


def _discoverDRONamespaces(dynClient: DynamicClient) -> Set[str]:
    """Discover IBM Data Reporter Operator namespaces.

    Namespaces are discovered from DataReporterConfig and MarketplaceConfig custom resources.
    If neither is found, the default DRO namespace (redhat-marketplace) is used when it exists.

    Args:
        dynClient (DynamicClient): Kubernetes Dynamic Client for API access

    Returns:
        set: Set of namespace names where DRO is installed
    """
    namespaces: Set[str] = set()
    for apiVersion, kind in DRO_DISCOVERY_RESOURCES:
        namespaces |= discoverNamespacesFromCR(dynClient=dynClient, kind=kind, apiVersion=apiVersion)

    if not namespaces and checkNamespaceExists(dynClient, DEFAULT_DRO_NAMESPACE):
        namespaces.add(DEFAULT_DRO_NAMESPACE)

    return namespaces


def addDROToCollectionPlan(plan, dynClient: DynamicClient, outputDir: str, noLogs: bool, ibmCRDs: list):
    """Add IBM Data Reporter Operator collection tasks to the collection plan.

    Discovers DRO namespaces and adds a collection group for each namespace, collecting
    DRO custom resources and ClusterServiceVersions along with the standard namespace
    resources (pods, pod logs, secrets, configmaps, routes, subscriptions, etc.).

    Args:
        plan (CollectionPlan): Collection plan to add tasks to
        dynClient (DynamicClient): Kubernetes Dynamic Client for API access
        outputDir (str): Base output directory for collected resources
        noLogs (bool): If True, skip pod log collection
        ibmCRDs (list): List of IBM CRD information for collection
    """
    logger.debug("Discovering IBM Data Reporter Operator namespaces")
    droNamespaces = _discoverDRONamespaces(dynClient)

    if not droNamespaces:
        logger.info("No IBM Data Reporter Operator namespaces discovered")
        return

    logger.info(f"Discovered {len(droNamespaces)} DRO namespace(s): {', '.join(sorted(droNamespaces))}")
    for ns in sorted(droNamespaces):
        tasks = generateNamespaceCollectionTasks(
            dynClient=dynClient,
            namespace=ns,
            outputDir=outputDir,
            noLogs=noLogs,
            customResources=DRO_RESOURCES,
            ibmCRDs=ibmCRDs,
        )
        plan.addGroup(f"IBM Data Reporter Operator ({ns})", tasks)
        logger.debug(f"Added {len(tasks)} DRO collection tasks for namespace {ns}")
