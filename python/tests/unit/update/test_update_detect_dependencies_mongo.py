# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

"""Reverse-engineered tests for UpdateApp.detectMongoDb.

All tests follow the GIVEN-WHEN-THEN convention.
"""

from unittest.mock import MagicMock

from kubernetes.dynamic.exceptions import NotFoundError, ResourceNotFoundError

from mas.cli.update.app import UpdateApp

# ---------------------------------------------------------------------------
# Minimal stub
# ---------------------------------------------------------------------------


def _makeStub(sno=False, mongoNamespacePreset="", catalogMongoVersion="7.0.14"):
    """Return a minimal UpdateApp stub for MongoDB tests."""

    class Stub(UpdateApp):
        def __init__(self):
            self._params = {}
            self.tuiMode = False
            self.printDescription = MagicMock()
            self.printHighlight = MagicMock()
            self.printWarning = MagicMock()
            self.promptForListSelect = MagicMock()
            self.mongoCurrentVersion = None
            self.mongoTargetVersion = None
            self.noConfirm = False
            self.chosenCatalog = {
                "mongo_extras_version_default": catalogMongoVersion,
                "db2_channel_default": "v12.1.0",
                "cpd_product_version_default": "5.2.0",
            }
            self.args = MagicMock()
            self.args.cpd_product_version = None
            self._dynClient = MagicMock()

        def isSNO(self):
            return sno

        def getParam(self, key):
            return self._params.get(key, "")

        def setParam(self, key, value):
            self._params[key] = value

    stub = Stub()
    if mongoNamespacePreset:
        stub.setParam("mongodb_namespace", mongoNamespacePreset)
    return stub


def _mockApi(stub, items):
    """Wire stub.dynamicClient to return *items* for any resources.get call."""
    mockApi = MagicMock()
    stub.dynamicClient.resources.get.return_value = mockApi
    mockApi.get.return_value.to_dict.return_value = {"items": items}
    return mockApi


def _crdNotFound(stub):
    """Wire stub.dynamicClient to raise ResourceNotFoundError on resources.get."""
    stub.dynamicClient.resources.get.side_effect = ResourceNotFoundError(MagicMock())


def _mongoItem(namespace, version):
    """Build a minimal MongoDBCommunity item dict."""
    return {"metadata": {"namespace": namespace}, "status": {"version": version}}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_detectMongoDb_crd_not_installed_returns_not_installed():
    """Test detectMongoDb when the MongoDBCommunity CRD is not installed.

    GIVEN the MongoDBCommunity CRD does not exist (ResourceNotFoundError)
    WHEN detectMongoDb is called
    THEN ok=True and message contains "not installed".
    """
    stub = _makeStub()
    _crdNotFound(stub)

    result = stub.detectMongoDb()

    assert result.ok is True
    assert "not installed" in result.message


def test_detectMongoDb_zero_instances_returns_not_installed():
    """Test detectMongoDb when the CRD exists but no instances are found.

    GIVEN the MongoDBCommunity CRD is installed but the items list is empty
    WHEN detectMongoDb is called
    THEN ok=True and message contains "not installed".
    """
    stub = _makeStub()
    _mockApi(stub, [])

    result = stub.detectMongoDb()

    assert result.ok is True
    assert "No MongoDb CE instances found" in result.message


def test_detectMongoDb_major_version_bump_returns_ok_and_sets_action():
    """Test detectMongoDb when a major version upgrade is required (e.g. v6→v7).

    GIVEN one MongoDBCommunity instance at v6.0.5 and catalog target v7.0.14
    WHEN detectMongoDb is called
    THEN ok=True, message mentions "will be updated", mongodb_action="install",
         mongoCurrentVersion and mongoTargetVersion are set.
    """
    stub = _makeStub(catalogMongoVersion="7.0.14")
    _mockApi(stub, [_mongoItem("mongo-ns", "6.0.5")])

    result = stub.detectMongoDb()

    assert result.ok is True
    assert "needs to be updated" in result.message
    assert stub.getParam("mongodb_action") == "install"
    assert stub.mongoCurrentVersion == "6.0.5"
    assert stub.mongoTargetVersion == "7.0.14"
    assert stub.getParam("mongodb_namespace") == "mongo-ns"
    assert stub.getParam("mongodb_version") == "7.0.14"


def test_detectMongoDb_minor_upgrade_same_major_returns_already_at_target():
    """Test detectMongoDb when current is lexicographically lower than the target (same major).

    The version comparison used is plain string comparison, so the "already at target"
    branch is reached when the target string is >= the current string.
    e.g. current="7.0.1", target="7.0.8": "7.0.8" >= "7.0.1" → else branch.

    GIVEN one instance at v7.0.1 and catalog target v7.0.8 (same major, target > current lexicographically)
    WHEN detectMongoDb is called
    THEN ok=True and message contains "already at the target version".
    """
    stub = _makeStub(catalogMongoVersion="7.0.8")
    _mockApi(stub, [_mongoItem("mongo-ns", "7.0.1")])

    result = stub.detectMongoDb()

    assert result.ok is True
    assert "already installed at version" in result.message


def test_detectMongoDb_already_at_exact_version_returns_already_at_target():
    """Test detectMongoDb when current version equals the catalog target.

    GIVEN one instance at v7.0.14 and catalog target v7.0.14 (no change)
    WHEN detectMongoDb is called
    THEN ok=True and message contains "already at the target version".
    """
    stub = _makeStub(catalogMongoVersion="7.0.14")
    _mockApi(stub, [_mongoItem("mongo-ns", "7.0.14")])

    result = stub.detectMongoDb()

    assert result.ok is True
    assert "already installed at version" in result.message


def test_detectMongoDb_downgrade_returns_ok_false():
    """Test detectMongoDb when the catalog target is lower than installed version.

    GIVEN one instance at v7.0.14 and catalog target v6.0.5 (downgrade)
    WHEN detectMongoDb is called
    THEN ok=False and message contains "cannot be downgraded".
    """
    stub = _makeStub(catalogMongoVersion="6.0.5")
    _mockApi(stub, [_mongoItem("mongo-ns", "7.0.14")])

    result = stub.detectMongoDb()

    assert result.ok is False
    assert "cannot be downgraded" in result.message


def test_detectMongoDb_multi_major_jump_returns_ok_false():
    """Test detectMongoDb blocks an update that skips more than one major version.

    GIVEN one instance at v4.4.21 and catalog target v6.0.12 (two majors ahead)
    WHEN detectMongoDb is called
    THEN ok=False, message names both versions, and no install action is set.
    """
    stub = _makeStub(catalogMongoVersion="6.0.12")
    _mockApi(stub, [_mongoItem("mongo-ns", "4.4.21")])

    result = stub.detectMongoDb()

    assert result.ok is False
    assert "cannot be updated directly" in result.message
    assert "4.4.21" in result.message
    assert "6.0.12" in result.message
    assert stub.getParam("mongodb_action") == ""


def test_detectMongoDb_6_to_8_jump_returns_ok_false():
    """Test detectMongoDb blocks a 6 to 8 jump, which must go through 7.

    GIVEN one instance at v6.0.12 and catalog target v8.0.32
    WHEN detectMongoDb is called
    THEN ok=False and message contains "cannot be updated directly".
    """
    stub = _makeStub(catalogMongoVersion="8.0.32")
    _mockApi(stub, [_mongoItem("mongo-ns", "6.0.12")])

    result = stub.detectMongoDb()

    assert result.ok is False
    assert "cannot be updated directly" in result.message


def test_detectMongoDb_single_major_jump_is_allowed():
    """Test detectMongoDb allows a single major version step (v7 to v8).

    GIVEN one instance at v7.0.23 and catalog target v8.0.32
    WHEN detectMongoDb is called
    THEN ok=True and mongodb_action="install".
    """
    stub = _makeStub(catalogMongoVersion="8.0.32")
    _mockApi(stub, [_mongoItem("mongo-ns", "7.0.23")])

    result = stub.detectMongoDb()

    assert result.ok is True
    assert stub.getParam("mongodb_action") == "install"


def test_detectMongoDb_preset_namespace_is_used_for_scoped_lookup():
    """Test detectMongoDb uses the pre-set mongodb_namespace param for scoped lookup.

    GIVEN mongodb_namespace is already set to "custom-mongo-ns"
    WHEN detectMongoDb is called
    THEN the API get() is called with namespace="custom-mongo-ns".
    """
    stub = _makeStub(mongoNamespacePreset="custom-mongo-ns", catalogMongoVersion="7.0.14")
    mockApi = MagicMock()
    stub.dynamicClient.resources.get.return_value = mockApi
    mockApi.get.return_value.to_dict.return_value = {"items": [_mongoItem("custom-mongo-ns", "7.0.14")]}

    stub.detectMongoDb()

    mockApi.get.assert_called_once_with(namespace="custom-mongo-ns")


def test_detectMongoDb_sets_replicas_3_for_multi_node():
    """Test detectMongoDb sets mongodb_replicas=3 when not SNO.

    GIVEN isSNO() returns False
    WHEN detectMongoDb is called
    THEN mongodb_replicas param is set to "3".
    """
    stub = _makeStub(sno=False)
    _crdNotFound(stub)

    stub.detectMongoDb()

    assert stub.getParam("mongodb_replicas") == "3"


def test_detectMongoDb_sets_replicas_1_for_sno():
    """Test detectMongoDb sets mongodb_replicas=1 when running on SNO.

    GIVEN isSNO() returns True
    WHEN detectMongoDb is called
    THEN mongodb_replicas param is set to "1".
    """
    stub = _makeStub(sno=True)
    _crdNotFound(stub)

    stub.detectMongoDb()

    assert stub.getParam("mongodb_replicas") == "1"


def test_detectMongoDb_not_found_error_returns_not_installed():
    """Test detectMongoDb treats NotFoundError identically to ResourceNotFoundError.

    GIVEN resources.get raises NotFoundError (namespace not found)
    WHEN detectMongoDb is called
    THEN ok=True and message contains "not installed".
    """
    stub = _makeStub()
    stub.dynamicClient.resources.get.side_effect = NotFoundError(MagicMock())

    result = stub.detectMongoDb()

    assert result.ok is True
    assert "not installed" in result.message


# ---------------------------------------------------------------------------
# MongoDB Community Operator -> MCK migration
# ---------------------------------------------------------------------------

COMMUNITY_OPERATOR_IMAGE = "quay.io/mongodb/mongodb-kubernetes-operator@sha256:c98909f8c5e0871b9b166180e1f932c2e33a79e495e4005946109fd731386a25"
MCK_OPERATOR_IMAGE = "quay.io/mongodb/mongodb-kubernetes@sha256:22e4ae882cff477adc99cb74bc979cb112d9e0abf37509298a3839fea274ae75"


def _wireMongoAndOperator(stub, mongoItems, operatorImage=None, operatorNotFound=False):
    """Wire resources.get to serve MongoDBCommunity items and the operator Deployment.

    Args:
        stub: The UpdateApp stub.
        mongoItems: Items returned for kind MongoDBCommunity.
        operatorImage: Image of the mongodb-kubernetes-operator Deployment.
        operatorNotFound: When True, getting the Deployment raises NotFoundError.
    """
    mongoApi = MagicMock()
    mongoApi.get.return_value.to_dict.return_value = {"items": mongoItems}

    deploymentApi = MagicMock()
    if operatorNotFound:
        deploymentApi.get.side_effect = NotFoundError(MagicMock())
    else:
        deploymentApi.get.return_value.to_dict.return_value = {"spec": {"template": {"spec": {"containers": [{"image": operatorImage}]}}}}

    def _get(api_version=None, kind=None):
        return deploymentApi if kind == "Deployment" else mongoApi

    stub.dynamicClient.resources.get.side_effect = _get
    return deploymentApi


def test_detectMongoDb_8_0_community_operator_requests_mck_migration():
    """Test detectMongoDb requests the MCK migration for an 8.0.x instance on the community operator.

    GIVEN one MongoDBCommunity instance at 8.0.29 managed by the community operator
    WHEN detectMongoDb is called
    THEN mongodb_mck_migration="true" and the user is notified without a prompt.
    """
    stub = _makeStub(catalogMongoVersion="8.0.38")
    _wireMongoAndOperator(stub, [_mongoItem("mongo-ns", "8.0.29")], COMMUNITY_OPERATOR_IMAGE)

    result = stub.detectMongoDb()

    assert result.ok is True
    assert stub.getParam("mongodb_mck_migration") == "true"
    stub.printDescription.assert_called_once()
    assert any("MongoDB Kubernetes Operator" in line for line in stub.printDescription.call_args[0][0])
    stub.promptForListSelect.assert_not_called()


def test_detectMongoDb_8_0_community_operator_still_updates_mongo_version():
    """Test detectMongoDb still sets the target version when the migration is requested.

    GIVEN one MongoDBCommunity instance at 8.0.29 on the community operator and catalog target 8.0.38
    WHEN detectMongoDb is called
    THEN mongodb_version is the catalog target and mongodb_namespace is set, so the later
         update-mongodb task keeps working after the migration task.
    """
    stub = _makeStub(catalogMongoVersion="8.0.38")
    _wireMongoAndOperator(stub, [_mongoItem("mongo-ns", "8.0.29")], COMMUNITY_OPERATOR_IMAGE)

    stub.detectMongoDb()

    assert stub.getParam("mongodb_namespace") == "mongo-ns"
    assert stub.getParam("mongodb_version") == "8.0.38"


def test_detectMongoDb_8_0_managed_by_mck_skips_migration_and_update():
    """Test detectMongoDb leaves an instance that is already managed by MCK alone.

    GIVEN one MongoDBCommunity instance at 8.0.29 whose operator deployment runs the MCK image
    WHEN detectMongoDb is called
    THEN ok=True, no migration is requested and mongodb_action is not set to install, so the
         community update path never replaces the MCK operator.
    """
    stub = _makeStub(catalogMongoVersion="8.0.38")
    _wireMongoAndOperator(stub, [_mongoItem("mongo-ns", "8.0.29")], MCK_OPERATOR_IMAGE)

    result = stub.detectMongoDb()

    assert result.ok is True
    assert "MCK" in result.message
    assert stub.getParam("mongodb_mck_migration") == ""
    assert stub.getParam("mongodb_action") == ""
    stub.printDescription.assert_not_called()


def test_detectMongoDb_8_0_mck_image_from_mirror_registry_is_detected():
    """Test detectMongoDb recognises the MCK operator image from a mirror registry.

    GIVEN an MCK operator image pulled through a mirror registry and referenced by tag
    WHEN detectMongoDb is called
    THEN the instance is treated as managed by MCK.
    """
    stub = _makeStub(catalogMongoVersion="8.0.38")
    _wireMongoAndOperator(stub, [_mongoItem("mongo-ns", "8.0.29")], "mirror.local:5000/ibmmas/mongodb/mongodb-kubernetes:1.6.1")

    stub.detectMongoDb()

    assert stub.getParam("mongodb_mck_migration") == ""


def test_detectMongoDb_8_0_without_operator_deployment_requests_migration():
    """Test detectMongoDb when the operator deployment cannot be found.

    GIVEN an 8.0.x instance and no mongodb-kubernetes-operator deployment (NotFoundError)
    WHEN detectMongoDb is called
    THEN the instance is not treated as MCK, so the migration is requested (the Ansible
         migration installs the operator).
    """
    stub = _makeStub(catalogMongoVersion="8.0.38")
    _wireMongoAndOperator(stub, [_mongoItem("mongo-ns", "8.0.29")], operatorNotFound=True)

    stub.detectMongoDb()

    assert stub.getParam("mongodb_mck_migration") == "true"


def test_detectMongoDb_8_0_in_tui_mode_requests_migration_without_printing():
    """Test detectMongoDb does not print the notice in TUI mode.

    GIVEN tuiMode is True and an 8.0.x instance on the community operator
    WHEN detectMongoDb is called
    THEN mongodb_mck_migration="true" and nothing is printed (the TUI shows it in the review).
    """
    stub = _makeStub(catalogMongoVersion="8.0.38")
    stub.tuiMode = True
    _wireMongoAndOperator(stub, [_mongoItem("mongo-ns", "8.0.29")], COMMUNITY_OPERATOR_IMAGE)

    stub.detectMongoDb()

    assert stub.getParam("mongodb_mck_migration") == "true"
    stub.printDescription.assert_not_called()


def test_detectMongoDb_pre_8_0_does_not_request_migration():
    """Test detectMongoDb does not migrate instances older than 8.0.

    GIVEN one MongoDBCommunity instance at 7.0.23 on the community operator
    WHEN detectMongoDb is called
    THEN no migration is requested and the operator deployment is never queried.
    """
    stub = _makeStub(catalogMongoVersion="8.0.38")
    deploymentApi = _wireMongoAndOperator(stub, [_mongoItem("mongo-ns", "7.0.23")], COMMUNITY_OPERATOR_IMAGE)

    stub.detectMongoDb()

    assert stub.getParam("mongodb_mck_migration") == ""
    deploymentApi.get.assert_not_called()
