#!/usr/bin/env python
# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

"""
Optional RBAC for the update pipeline.

Most of the files in rbac/update/pipeline/ are listed in kustomization.yaml and are always applied.  The ones handled here are
not: each one gives the update pipeline access to a dependency (Db2, Kafka, ...) in the namespace where that dependency is
installed, and a RoleBinding cannot be created in a namespace that does not exist.  The dependency namespaces are not created
by the update RBAC, because the update pipeline's dependency tasks use "the namespace does not exist" to mean "nothing to update".

This module finds the dependencies installed on the cluster and renders the manifests that go with them.
"""

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

import yaml
from kubernetes.dynamic import DynamicClient
from kubernetes.dynamic.exceptions import NotFoundError, ResourceNotFoundError

logger = logging.getLogger(__name__)


@dataclass
class OptionalUpdateManifest:
    """An optional file from rbac/update/pipeline/ that applies to this cluster.

    Attributes:
        manifest: File name in rbac/update/pipeline/.
        description: What was found on the cluster, shown to the user.
        defaultNamespace: The namespace written in the file, for a file that works in a namespace that can be changed.
        namespaces: Namespaces to apply the file to, replacing defaultNamespace.  The file is applied once per namespace.
        onlyNamespaces: When set, only the documents in these namespaces (and cluster-scoped ones) are applied, for a file that
            has documents for more than one dependency namespace and only some of them are installed.
        component: The name of the dependency this file is for, shown by "mas setup-rbac --action update".
    """

    manifest: str
    description: str
    defaultNamespace: Optional[str] = None
    namespaces: list[str] = field(default_factory=list)
    onlyNamespaces: Optional[list[str]] = None
    component: str = ""


def namespaceExists(dynClient: DynamicClient, name: str) -> bool:
    """True when the namespace exists on the cluster."""
    try:
        dynClient.resources.get(api_version="v1", kind="Namespace").get(name=name)
        return True
    except NotFoundError:
        return False


def _instances(dynClient: DynamicClient, apiVersion: str, kind: str, namespace: Optional[str] = None) -> list[dict]:
    """All instances of a custom resource, an empty list when the CRD is not installed."""
    try:
        api = dynClient.resources.get(api_version=apiVersion, kind=kind)
        response = api.get(namespace=namespace) if namespace else api.get()
        return response.to_dict()["items"]
    except (ResourceNotFoundError, NotFoundError):
        return []


def _instanceNamespaces(dynClient: DynamicClient, apiVersion: str, kinds: list[str]) -> list[str]:
    namespaces = set()
    for kind in kinds:
        for item in _instances(dynClient, apiVersion, kind):
            namespaces.add(item["metadata"]["namespace"])
    return sorted(namespaces)


def _subscriptionNamespaces(dynClient: DynamicClient, packageName: str) -> set[str]:
    """The namespaces with a Subscription to the given operator package."""
    subscriptions = _instances(dynClient, "operators.coreos.com/v1alpha1", "Subscription")
    return {sub["metadata"]["namespace"] for sub in subscriptions if sub.get("spec", {}).get("name") == packageName}


def _storageNamespaces(dynClient: DynamicClient) -> list[str]:
    """The storage namespaces where the ocs role has something to update.

    The ocs role looks for the ocs-operator and odf-operator in openshift-storage, a namespace that only exists is not enough.  The
    Local Storage Operator is only touched when OCS is migrated to ODF (OCS installed, ODF not).
    """
    ocs = "openshift-storage" in _subscriptionNamespaces(dynClient, "ocs-operator")
    odf = "openshift-storage" in _subscriptionNamespaces(dynClient, "odf-operator")
    namespaces = []
    if ocs or odf:
        namespaces.append("openshift-storage")
    if ocs and not odf and "openshift-local-storage" in _subscriptionNamespaces(dynClient, "local-storage-operator"):
        namespaces.append("openshift-local-storage")
    return namespaces


def _rhoaiV2Installed(dynClient: DynamicClient) -> bool:
    """RHOAI v2 is replaced by v3 during the update (the same check as 'mas update')."""
    try:
        api = dynClient.resources.get(api_version="operators.coreos.com/v1alpha1", kind="Subscription")
        subscription = api.get(namespace="redhat-ods-operator", name="rhods-operator").to_dict()
    except (ResourceNotFoundError, NotFoundError):
        return False
    match = re.match(r"^rhods-operator\.v?(\d+)\.", subscription.get("status", {}).get("installedCSV", ""))
    return bool(match) and int(match.group(1)) == 2


def _odhInstalled(dynClient: DynamicClient) -> bool:
    """ODH is migrated to RHOAI during the update (the same check as 'mas update')."""
    subscriptions = _instances(dynClient, "operators.coreos.com/v1alpha1", "Subscription", namespace="openshift-operators")
    return any(sub.get("spec", {}).get("name") == "opendatahub-operator" for sub in subscriptions)


def detectOptionalUpdateManifests(dynClient: DynamicClient) -> list[OptionalUpdateManifest]:
    """Find the optional update RBAC files that apply to the dependencies installed on the cluster."""
    found: list[OptionalUpdateManifest] = []

    # OpenShift Data Foundation / OCS and the Local Storage Operator, only when the operators are installed
    storageNamespaces = _storageNamespaces(dynClient)
    if storageNamespaces:
        found.append(
            OptionalUpdateManifest("ocs.yaml", f"OpenShift Data Foundation ({', '.join(storageNamespaces)})", onlyNamespaces=storageNamespaces, component="ODF")
        )

    # IBM Db2
    db2Namespaces = _instanceNamespaces(dynClient, "db2u.databases.ibm.com/v1", ["Db2uCluster", "Db2uInstance"])
    if db2Namespaces:
        found.append(OptionalUpdateManifest("db2u.yaml", f"IBM Db2 ({', '.join(db2Namespaces)})", "db2u", db2Namespaces, component="IBM Db2"))
        # Db2 installed by Common Services, the manifest only applies when that namespace exists
        found.append(OptionalUpdateManifest("ibm-common-services.yaml", "IBM Common Services (Db2)", component="IBM Db2"))

    # Apache Kafka
    kafkaNamespaces = _instanceNamespaces(dynClient, "kafka.strimzi.io/v1beta2", ["Kafka"])
    if kafkaNamespaces:
        found.append(OptionalUpdateManifest("kafka.yaml", f"Apache Kafka ({', '.join(kafkaNamespaces)})", "strimzi", kafkaNamespaces, component="Apache Kafka"))

    # MongoDB Community Edition
    mongoNamespaces = _instanceNamespaces(dynClient, "mongodbcommunity.mongodb.com/v1", ["MongoDBCommunity"])
    if mongoNamespaces:
        found.append(
            OptionalUpdateManifest("mongodb.yaml", f"MongoDB Community ({', '.join(mongoNamespaces)})", "mongoce", mongoNamespaces, component="MongoDB")
        )

    # Grafana Operator v4 is migrated to v5.  v4 is integreatly.org/v1alpha1, v5 is grafana.integreatly.org/v1beta1, so a v5 instance is never found here.
    grafanaNamespaces = _instanceNamespaces(dynClient, "integreatly.org/v1alpha1", ["Grafana"])
    if grafanaNamespaces:
        found.append(
            OptionalUpdateManifest(
                "grafana.yaml", f"Grafana Operator v4 ({', '.join(grafanaNamespaces)})", "grafana", grafanaNamespaces, component="Grafana v4"
            )
        )

    # AI Service: the aiservice-migration task moves each tenant out of the AI Service namespace (aiservice-<instance id>) into a
    # namespace of its own, named after the AIServiceTenant CR.  Tenants that are already in their own namespace are not migrated.
    aiServiceNamespaces = _instanceNamespaces(dynClient, "aiservice.ibm.com/v1", ["AIServiceApp"])
    if aiServiceNamespaces:
        found.append(
            OptionalUpdateManifest(
                "aiservice.yaml", f"AI Service ({', '.join(aiServiceNamespaces)})", "aiservice-instance", aiServiceNamespaces, component="AI Service"
            )
        )
        tenants = sorted(
            tenant["metadata"]["name"]
            for tenant in _instances(dynClient, "aiservice.ibm.com/v1", "AIServiceTenant")
            if tenant["metadata"]["namespace"] in aiServiceNamespaces
        )
        if tenants:
            found.append(
                OptionalUpdateManifest(
                    "aiservice-tenant.yaml", f"AI Service tenants ({', '.join(tenants)})", "aiservice-tenant", tenants, component="AI Service"
                )
            )

    # Cloud Pak for Data is only updated when there is a single instance, in ibm-cpd (the same rules as 'mas update')
    cpds = _instances(dynClient, "cpd.ibm.com/v1", "Ibmcpd")
    if len(cpds) == 1 and cpds[0]["metadata"]["namespace"] == "ibm-cpd":
        found.append(OptionalUpdateManifest("cp4d.yaml", "IBM Cloud Pak for Data (ibm-cpd)", component="Cloud Pak for Data"))

    # Open Data Hub or RHOAI v2 is replaced by RHOAI v3
    if _odhInstalled(dynClient):
        found.append(OptionalUpdateManifest("rhoai.yaml", "Open Data Hub, migrated to Red Hat OpenShift AI", component="RHOAI/ODH"))
    elif _rhoaiV2Installed(dynClient):
        found.append(OptionalUpdateManifest("rhoai.yaml", "Red Hat OpenShift AI v2, replaced by v3", component="RHOAI/ODH"))

    return found


def renderOptionalUpdateManifest(
    content: str,
    namespaceExists: Callable[[str], bool],
    defaultNamespace: Optional[str] = None,
    namespace: Optional[str] = None,
) -> str:
    """Render a manifest for one namespace.

    The namespace the file is written for is replaced with the one found on the cluster, in the namespace of each document and in
    the resourceNames of the rules on namespaces.  Documents in a namespace that does not
    exist are removed, because they cannot be created: for example the Local Storage Operator part of ocs.yaml when only
    OpenShift Data Foundation is installed.  A Namespace in the file counts as existing, those are created on purpose.

    Returns:
        str: The manifest, or an empty string when nothing in it can be applied.
    """
    replace = bool(defaultNamespace and namespace and namespace != defaultNamespace)
    if replace:
        content = re.sub(rf"(?m)^(\s*namespace:\s*){re.escape(str(defaultNamespace))}\s*$", rf"\g<1>{namespace}", content)

    docs = [doc for doc in yaml.safe_load_all(content) if doc]
    if replace:
        # A Namespace written in the file for the default namespace is renamed too
        for doc in docs:
            if doc.get("kind") == "Namespace" and doc["metadata"]["name"] == defaultNamespace:
                doc["metadata"]["name"] = namespace
            # A rule on namespaces (for example to delete one) names the default namespace in resourceNames
            for rule in doc.get("rules", []):
                if "namespaces" in rule.get("resources", []) and "resourceNames" in rule:
                    rule["resourceNames"] = [namespace if name == defaultNamespace else name for name in rule["resourceNames"]]
    createdNamespaces: set[Any] = {doc["metadata"]["name"] for doc in docs if doc.get("kind") == "Namespace"}

    kept = []
    for doc in docs:
        docNamespace = doc.get("metadata", {}).get("namespace")
        if docNamespace and docNamespace not in createdNamespaces and not namespaceExists(docNamespace):
            logger.debug(f"Skipping {doc.get('kind')}/{doc['metadata'].get('name')}: namespace {docNamespace} does not exist")
            continue
        kept.append(doc)

    return yaml.safe_dump_all(kept, sort_keys=False) if kept else ""
