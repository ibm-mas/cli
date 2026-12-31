# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
# *****************************************************************************

"""Unit tests for the optional RBAC of 'mas setup-rbac --action update'."""

from os import path
from unittest.mock import MagicMock, patch

import pytest
import yaml
from kubernetes.dynamic.exceptions import NotFoundError, ResourceNotFoundError

from mas.cli.setup_rbac.app import SetupRBACApp
from mas.cli.setup_rbac.optional_update_rbac import detectOptionalUpdateManifests, renderOptionalUpdateManifest

_PIPELINE_DIR = path.join(path.dirname(__file__), "..", "..", "..", "rbac", "update", "pipeline")
_OPTIONAL_MANIFESTS = [
    "ocs.yaml",
    "db2u.yaml",
    "ibm-common-services.yaml",
    "kafka.yaml",
    "mongodb.yaml",
    "grafana.yaml",
    "aiservice.yaml",
    "aiservice-tenant.yaml",
    "cp4d.yaml",
    "rhoai.yaml",
]


class _FakeCluster:
    """A dynamic client with a set of namespaces and custom resource instances.

    instances maps (apiVersion, kind) to a list of (namespace, extra fields); a (apiVersion, kind) that is not a key is a CRD that
    is not installed.
    """

    def __init__(self, namespaces=(), instances=None):
        self.namespaces = set(namespaces)
        self.instances = instances or {}
        self.resources = MagicMock()
        self.resources.get.side_effect = self._getResource

    def _getResource(self, api_version, kind):
        if (api_version, kind) == ("v1", "Namespace"):
            api = MagicMock()
            api.get.side_effect = self._getNamespace
            return api
        if (api_version, kind) not in self.instances:
            raise ResourceNotFoundError(f"{api_version}/{kind}")

        def get(name=None, namespace=None):
            items = [
                {"metadata": {"namespace": ns, "name": name or kind.lower()}, **extra}
                for ns, extra in self.instances[(api_version, kind)]
                if namespace is None or ns == namespace
            ]
            if name is not None:
                if not items:
                    raise NotFoundError(MagicMock(status=404, reason="Not Found", data="{}"))
                return MagicMock(to_dict=lambda: items[0])
            return MagicMock(to_dict=lambda: {"items": items})

        api = MagicMock()
        api.get.side_effect = get
        return api

    def _getNamespace(self, name):
        if name not in self.namespaces:
            raise NotFoundError(MagicMock(status=404, reason="Not Found", data="{}"))
        return MagicMock()


def _detected(cluster):
    return {m.manifest: m for m in detectOptionalUpdateManifests(cluster)}


# --- renderOptionalUpdateManifest -------------------------------------------------------------------------------------------

_SAMPLE = """
# namespace: db2u in a comment is not changed
apiVersion: v1
kind: Namespace
metadata:
  name: created
---
kind: RoleBinding
metadata:
  name: a
  namespace: db2u
subjects:
  - kind: ServiceAccount
    name: sa
    namespace: mas-pipelines
---
kind: RoleBinding
metadata: {name: b, namespace: db2u2}
---
kind: RoleBinding
metadata: {name: c, namespace: created}
---
kind: RoleBinding
metadata: {name: d, namespace: missing}
---
kind: ClusterRole
metadata: {name: e}
"""


def _render(content, existing, defaultNamespace=None, namespace=None):
    out = renderOptionalUpdateManifest(content, lambda ns: ns in existing, defaultNamespace, namespace)
    return [(d["kind"], d["metadata"]["name"], d["metadata"].get("namespace")) for d in yaml.safe_load_all(out)] if out else []


def test_render_replaces_only_the_default_namespace():
    docs = _render(_SAMPLE, existing={"mydb2", "db2u2"}, defaultNamespace="db2u", namespace="mydb2")
    assert ("RoleBinding", "a", "mydb2") in docs
    # db2u2 is a different namespace that only starts with the default, the service account namespace is also not changed
    assert ("RoleBinding", "b", "db2u2") in docs
    out = renderOptionalUpdateManifest(_SAMPLE, lambda ns: True, "db2u", "mydb2")
    assert "namespace: mas-pipelines" in out


def test_render_replaces_the_default_namespace_in_resource_names_of_rules_on_namespaces_only():
    content = """
kind: ClusterRole
metadata: {name: a}
rules:
  - apiGroups: [""]
    resources: [namespaces]
    resourceNames: [grafana, other]
    verbs: [delete]
  - apiGroups: [rbac.authorization.k8s.io]
    resources: [clusterroles]
    resourceNames: [grafana]
    verbs: [delete]
  - nonResourceURLs: [/metrics]
    verbs: [get]
"""
    rules = yaml.safe_load(renderOptionalUpdateManifest(content, lambda ns: True, "grafana", "grafana-v4"))["rules"]
    assert rules[0]["resourceNames"] == ["grafana-v4", "other"]
    # Only rules on namespaces are changed, a ClusterRole that happens to be called like the namespace is not
    assert rules[1]["resourceNames"] == ["grafana"]
    # Nothing is changed when the namespace found on the cluster is the one the file is written for
    rules = yaml.safe_load(renderOptionalUpdateManifest(content, lambda ns: True, "grafana", "grafana"))["rules"]
    assert rules[0]["resourceNames"] == ["grafana", "other"]


def test_grafana_manifest_lets_the_pipeline_delete_only_the_v4_namespace_that_was_found():
    with open(path.join(_PIPELINE_DIR, "grafana.yaml")) as f:
        content = f.read()

    def deletableNamespaces(out):
        return [
            rule["resourceNames"]
            for doc in yaml.safe_load_all(out)
            for rule in doc.get("rules", [])
            if "namespaces" in rule.get("resources", []) and "delete" in rule["verbs"]
        ]

    assert deletableNamespaces(renderOptionalUpdateManifest(content, lambda ns: True, "grafana", "grafana")) == [["grafana"]]
    assert deletableNamespaces(renderOptionalUpdateManifest(content, lambda ns: True, "grafana", "grafana-v4")) == [["grafana-v4"]]


def test_render_drops_documents_in_namespaces_that_do_not_exist():
    docs = _render(_SAMPLE, existing={"db2u"})
    assert ("RoleBinding", "a", "db2u") in docs
    assert ("RoleBinding", "b", "db2u2") not in docs
    assert ("RoleBinding", "d", "missing") not in docs


def test_render_keeps_namespaces_created_by_the_file_and_cluster_scoped_documents():
    docs = _render(_SAMPLE, existing=set())
    assert ("Namespace", "created", None) in docs
    assert ("RoleBinding", "c", "created") in docs
    assert ("ClusterRole", "e", None) in docs


def test_render_returns_nothing_when_no_document_can_be_applied():
    assert renderOptionalUpdateManifest("kind: Role\nmetadata: {name: a, namespace: missing}\n", lambda ns: False) == ""


# --- the manifests in rbac/update/pipeline ----------------------------------------------------------------------------------


@pytest.mark.parametrize("manifest", _OPTIONAL_MANIFESTS)
def test_optional_manifests_are_valid_and_not_in_the_default_bundle(manifest):
    with open(path.join(_PIPELINE_DIR, manifest)) as f:
        docs = [d for d in yaml.safe_load_all(f) if d]
    assert docs
    for doc in docs:
        assert {"apiVersion", "kind", "metadata"} <= set(doc)
    with open(path.join(_PIPELINE_DIR, "..", "kustomization.yaml")) as f:
        assert f"pipeline/{manifest}" not in yaml.safe_load(f)["resources"]


@pytest.mark.parametrize("manifest", _OPTIONAL_MANIFESTS)
def test_optional_manifests_render_with_all_namespaces_present(manifest):
    with open(path.join(_PIPELINE_DIR, manifest)) as f:
        content = f.read()
    out = renderOptionalUpdateManifest(content, lambda ns: True)
    assert len(list(yaml.safe_load_all(out))) == len([d for d in yaml.safe_load_all(content) if d])


@pytest.mark.parametrize(
    "manifest, defaultNamespace",
    [
        ("db2u.yaml", "db2u"),
        ("kafka.yaml", "strimzi"),
        ("mongodb.yaml", "mongoce"),
        ("grafana.yaml", "grafana"),
        ("aiservice.yaml", "aiservice-instance"),
        ("aiservice-tenant.yaml", "aiservice-tenant"),
    ],
)
def test_namespace_specific_manifests_move_to_another_namespace(manifest, defaultNamespace):
    with open(path.join(_PIPELINE_DIR, manifest)) as f:
        content = f.read()
    out = renderOptionalUpdateManifest(content, lambda ns: True, defaultNamespace, "custom")
    namespaces = {d["metadata"].get("namespace") for d in yaml.safe_load_all(out)}
    assert "custom" in namespaces
    assert defaultNamespace not in namespaces


def test_rhoai_and_grafana_create_only_the_namespaces_that_the_update_creates_anyway():
    created = {}
    for manifest in ("grafana.yaml", "rhoai.yaml"):
        with open(path.join(_PIPELINE_DIR, manifest)) as f:
            created[manifest] = {d["metadata"]["name"] for d in yaml.safe_load_all(f) if d and d["kind"] == "Namespace"}
    assert created["grafana.yaml"] == {"grafana5"}
    assert created["rhoai.yaml"] == {"redhat-ods-operator", "redhat-ods-applications"}


def test_the_aiservice_tenant_namespace_is_renamed_with_its_role_binding():
    with open(path.join(_PIPELINE_DIR, "aiservice-tenant.yaml")) as f:
        content = f.read()
    out = list(yaml.safe_load_all(renderOptionalUpdateManifest(content, lambda ns: False, "aiservice-tenant", "aiservice-a-t1")))
    assert [d["metadata"]["name"] for d in out if d["kind"] == "Namespace"] == ["aiservice-a-t1"]
    # The RoleBinding is kept even though no namespace exists, because the file creates the namespace
    assert {d["metadata"]["namespace"] for d in out if d["kind"] in ("Role", "RoleBinding")} == {"aiservice-a-t1"}


# --- detectOptionalUpdateManifests ------------------------------------------------------------------------------------------


def test_nothing_is_detected_on_a_cluster_without_dependencies():
    assert detectOptionalUpdateManifests(_FakeCluster()) == []


def test_db2_is_detected_in_every_namespace_with_an_instance():
    cluster = _FakeCluster(
        instances={
            ("db2u.databases.ibm.com/v1", "Db2uCluster"): [("db2u", {})],
            ("db2u.databases.ibm.com/v1", "Db2uInstance"): [("other", {})],
        }
    )
    detected = _detected(cluster)
    assert detected["db2u.yaml"].namespaces == ["db2u", "other"]
    assert detected["db2u.yaml"].defaultNamespace == "db2u"
    assert "ibm-common-services.yaml" in detected


def test_a_db2_namespace_without_an_instance_is_not_detected():
    assert _detected(_FakeCluster(namespaces={"db2u"})) == {}


_SUBSCRIPTIONS = ("operators.coreos.com/v1alpha1", "Subscription")


def _subscription(namespace, package):
    return (namespace, {"spec": {"name": package}})


def test_storage_namespaces_without_the_operators_are_not_detected():
    assert _detected(_FakeCluster(namespaces={"openshift-storage", "openshift-local-storage"})) == {}
    unrelated = _FakeCluster(namespaces={"openshift-storage"}, instances={_SUBSCRIPTIONS: [_subscription("openshift-storage", "something-else")]})
    assert _detected(unrelated) == {}


def test_odf_is_detected_from_its_operator_and_does_not_need_local_storage():
    cluster = _FakeCluster(
        instances={_SUBSCRIPTIONS: [_subscription("openshift-storage", "odf-operator"), _subscription("openshift-local-storage", "local-storage-operator")]}
    )
    assert _detected(cluster)["ocs.yaml"].onlyNamespaces == ["openshift-storage"]


def test_ocs_is_detected_with_local_storage_only_when_it_is_migrated_to_odf():
    ocs = _subscription("openshift-storage", "ocs-operator")
    lso = _subscription("openshift-local-storage", "local-storage-operator")
    assert _detected(_FakeCluster(instances={_SUBSCRIPTIONS: [ocs, lso]}))["ocs.yaml"].onlyNamespaces == ["openshift-storage", "openshift-local-storage"]
    assert _detected(_FakeCluster(instances={_SUBSCRIPTIONS: [ocs]}))["ocs.yaml"].onlyNamespaces == ["openshift-storage"]


def test_kafka_and_mongodb_are_detected():
    cluster = _FakeCluster(
        instances={
            ("kafka.strimzi.io/v1beta2", "Kafka"): [("amq", {})],
            ("mongodbcommunity.mongodb.com/v1", "MongoDBCommunity"): [("mongoce", {})],
        }
    )
    detected = _detected(cluster)
    assert detected["kafka.yaml"].namespaces == ["amq"]
    assert detected["mongodb.yaml"].namespaces == ["mongoce"]


def test_aiservice_tenants_are_detected_only_in_the_aiservice_namespace():
    apps = ("aiservice.ibm.com/v1", "AIServiceApp")
    tenants = ("aiservice.ibm.com/v1", "AIServiceTenant")

    def tenant(namespace, name):
        return (namespace, {"metadata": {"namespace": namespace, "name": name}})

    # 9.1 tenants live in the AI Service namespace, tenants that already have their own namespace are not migrated
    cluster = _FakeCluster(
        instances={apps: [("aiservice-a", {})], tenants: [tenant("aiservice-a", "aiservice-a-t1"), tenant("aiservice-a-t2", "aiservice-a-t2")]}
    )
    detected = _detected(cluster)
    assert detected["aiservice.yaml"].namespaces == ["aiservice-a"]
    assert detected["aiservice-tenant.yaml"].namespaces == ["aiservice-a-t1"]
    assert detected["aiservice-tenant.yaml"].defaultNamespace == "aiservice-tenant"

    withoutTenants = _detected(_FakeCluster(instances={apps: [("aiservice-a", {})]}))
    assert list(withoutTenants) == ["aiservice.yaml"]


def test_grafana_v5_is_not_reported_as_grafana_v4():
    v5Only = _FakeCluster(instances={("grafana.integreatly.org/v1beta1", "Grafana"): [("grafana5", {})]})
    assert detectOptionalUpdateManifests(v5Only) == []
    v4 = _FakeCluster(instances={("integreatly.org/v1alpha1", "Grafana"): [("grafana", {})]})
    assert _detected(v4)["grafana.yaml"].namespaces == ["grafana"]


@pytest.mark.parametrize(
    "instances, expected",
    [
        ([("ibm-cpd", {})], True),
        ([("elsewhere", {})], False),
        ([("ibm-cpd", {}), ("other", {})], False),
        ([], False),
    ],
)
def test_cp4d_is_detected_only_for_a_single_instance_in_ibm_cpd(instances, expected):
    assert ("cp4d.yaml" in _detected(_FakeCluster(instances={("cpd.ibm.com/v1", "Ibmcpd"): instances}))) is expected


def test_rhoai_is_detected_for_odh_and_for_rhoai_v2_but_not_v3():
    subscriptions = ("operators.coreos.com/v1alpha1", "Subscription")
    odh = _FakeCluster(instances={subscriptions: [("openshift-operators", {"spec": {"name": "opendatahub-operator"}})]})
    assert "rhoai.yaml" in _detected(odh)

    v2 = _FakeCluster(instances={subscriptions: [("redhat-ods-operator", {"status": {"installedCSV": "rhods-operator.2.25.0"}})]})
    assert "rhoai.yaml" in _detected(v2)

    v3 = _FakeCluster(instances={subscriptions: [("redhat-ods-operator", {"status": {"installedCSV": "rhods-operator.3.0.0"}})]})
    assert "rhoai.yaml" not in _detected(v3)


# --- SetupRBACApp.applyOptionalUpdateRBAC ------------------------------------------------------------------------------------

_PATCH_BASE = "mas.cli.setup_rbac.app"


def _makeApp(cluster) -> SetupRBACApp:
    app = SetupRBACApp.__new__(SetupRBACApp)
    app._dynClient = cluster
    return app


def test_apply_optional_update_rbac_applies_a_bundle_per_namespace_and_never_creates_namespaces():
    cluster = _FakeCluster(
        namespaces={"db2u", "other", "openshift-storage", "openshift-local-storage"},
        instances={
            ("db2u.databases.ibm.com/v1", "Db2uCluster"): [("db2u", {}), ("other", {})],
            # ODF is installed, so the existing openshift-local-storage namespace is not part of the update
            _SUBSCRIPTIONS: [_subscription("openshift-storage", "odf-operator"), _subscription("openshift-local-storage", "local-storage-operator")],
        },
    )
    applied = []

    def capture(**kwargs):
        with open(path.join(kwargs["installRBACDir"], "kustomization.yaml")) as f:
            manifest = yaml.safe_load(f)["resources"][0]
        with open(path.join(kwargs["installRBACDir"], manifest)) as f:
            applied.append((manifest, list(yaml.safe_load_all(f))))

    with patch(f"{_PATCH_BASE}.prepareInstallRBAC", side_effect=capture) as prepare:
        app = _makeApp(cluster)
        app.applyOptionalUpdateRBAC("mas-pipelines", app.planOptionalUpdateRBAC(path.join(_PIPELINE_DIR, "..")))

    # ocs.yaml once (only the namespaces that exist), db2u.yaml once for each of the two namespaces
    assert [name for name, _ in applied] == ["ocs.yaml", "db2u.yaml", "db2u.yaml"]
    assert all(call.kwargs["namespace"] == "mas-pipelines" and call.kwargs["instanceId"] == "" for call in prepare.call_args_list)
    db2Namespaces = [{d["metadata"]["namespace"] for d in docs if d["kind"] == "RoleBinding"} for name, docs in applied if name == "db2u.yaml"]
    assert db2Namespaces == [{"db2u"}, {"other"}]
    ocsNamespaces = {d["metadata"].get("namespace") for d in applied[0][1]}
    assert "openshift-local-storage" not in ocsNamespaces
    assert not [d for _, docs in applied for d in docs if d["kind"] == "Namespace"]


def test_apply_optional_update_rbac_does_nothing_without_dependencies():
    with patch(f"{_PATCH_BASE}.prepareInstallRBAC") as prepare:
        app = _makeApp(_FakeCluster())
        app.applyOptionalUpdateRBAC("mas-pipelines", app.planOptionalUpdateRBAC(path.join(_PIPELINE_DIR, "..")))
    prepare.assert_not_called()


# --- the component names shown by "mas setup-rbac --action update" -------------------------------------------------------------


def test_every_detected_manifest_has_a_component_name():
    cluster = _FakeCluster(
        namespaces={"db2u", "strimzi", "mongoce", "ibm-cpd", "openshift-storage"},
        instances={
            ("db2u.databases.ibm.com/v1", "Db2uCluster"): [("db2u", {})],
            ("kafka.strimzi.io/v1beta2", "Kafka"): [("strimzi", {})],
            ("mongodbcommunity.mongodb.com/v1", "MongoDBCommunity"): [("mongoce", {})],
            ("integreatly.org/v1alpha1", "Grafana"): [("grafana", {})],
            ("aiservice.ibm.com/v1", "AIServiceApp"): [("aiservice-a", {})],
            ("aiservice.ibm.com/v1", "AIServiceTenant"): [("aiservice-a", {})],
            ("cpd.ibm.com/v1", "Ibmcpd"): [("ibm-cpd", {})],
            _SUBSCRIPTIONS: [
                _subscription("openshift-storage", "odf-operator"),
                _subscription("openshift-operators", "opendatahub-operator"),
            ],
        },
    )
    detected = detectOptionalUpdateManifests(cluster)
    assert {m.manifest for m in detected} == set(_OPTIONAL_MANIFESTS)
    assert all(m.component for m in detected)
