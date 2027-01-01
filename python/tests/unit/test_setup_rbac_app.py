# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

"""Tests for the 'mas setup-rbac' command."""

from unittest.mock import MagicMock

import os

import pytest

from mas.cli.setup_rbac import app as setupRbacModule
from mas.cli.setup_rbac.app import SetupRBACApp


def makeBundle(root, withAIService=False, withManageFoundation=False, withDb2NoRootSquash=False) -> str:
    """Create a minimal RBAC bundle below root and return its path."""
    root.mkdir(parents=True)
    (root / "kustomization.yaml").write_text("resources: []\n")
    if withAIService:
        (root / "pipeline").mkdir()
        (root / "pipeline" / "aiservice.yaml").write_text("name: {{ aiservice_instance_id }}\n")
    if withManageFoundation:
        (root / "manage-foundation").mkdir()
    if withDb2NoRootSquash:
        (root / "db2-norootsquash").mkdir()
    return str(root)


@pytest.fixture
def app(monkeypatch):
    """Create a SetupRBACApp with cluster access and console output mocked out."""
    instance = SetupRBACApp.__new__(SetupRBACApp)
    instance.spinner = {"interval": 80, "frames": ["-"]}
    instance.successIcon = "ok"
    instance._dynClient = MagicMock()
    instance.connect = MagicMock()
    instance.fatalError = MagicMock(side_effect=SystemExit(1))
    for name in ("printH1", "printDescription", "printSummary", "printHighlight"):
        setattr(instance, name, MagicMock())

    monkeypatch.setattr(setupRbacModule, "prepareInstallRBAC", MagicMock())
    monkeypatch.setattr(setupRbacModule, "getInstalledApps", MagicMock(return_value=["manage"]))
    monkeypatch.setattr(setupRbacModule, "getMasChannel", MagicMock(return_value="9.1.x"))
    monkeypatch.setattr(setupRbacModule, "getStorageClasses", MagicMock(return_value=[]))
    return instance


def run(app, bundleDir, *argv):
    """Run setupRBAC against bundleDir."""
    app._findRBACDir = MagicMock(return_value=bundleDir)
    app.setupRBAC(list(argv))


def test_install_applies_bundle_for_all_apps(app, tmp_path):
    """GIVEN the install action WHEN setupRBAC runs THEN the bundle is applied without app scoping."""
    bundleDir = makeBundle(tmp_path / "install")

    run(app, bundleDir, "-i", "inst1")

    setupRbacModule.prepareInstallRBAC.assert_called_once()
    kwargs = setupRbacModule.prepareInstallRBAC.call_args.kwargs
    assert kwargs["installRBACDir"] == bundleDir
    assert kwargs["namespace"] == "mas-inst1-pipelines"
    assert kwargs["apps"] is None
    setupRbacModule.getInstalledApps.assert_not_called()


def test_install_with_aiservice_applies_extra_bundle(app, tmp_path):
    """GIVEN --aiservice-instance-id WHEN installing THEN the AI Service manifest is applied with the ID substituted."""
    bundleDir = makeBundle(tmp_path / "install", withAIService=True)
    applied = []
    setupRbacModule.prepareInstallRBAC.side_effect = lambda **kw: applied.append(kw["installRBACDir"])

    run(app, bundleDir, "-i", "inst1", "-a", "ai1")

    assert applied[0] == bundleDir
    assert len(applied) == 2
    assert applied[1] != bundleDir


def test_install_with_aiservice_missing_manifest_is_skipped(app, tmp_path):
    """GIVEN no aiservice.yaml in the bundle WHEN installing with an AI Service ID THEN only the main bundle is applied."""
    bundleDir = makeBundle(tmp_path / "install")

    run(app, bundleDir, "-i", "inst1", "-a", "ai1")

    assert setupRbacModule.prepareInstallRBAC.call_count == 1


def test_invalid_aiservice_id_is_rejected(app, tmp_path):
    """GIVEN an invalid AI Service ID WHEN setupRBAC runs THEN it exits before connecting to the cluster."""
    bundleDir = makeBundle(tmp_path / "install")

    with pytest.raises(SystemExit):
        run(app, bundleDir, "-i", "inst1", "-a", "Bad_ID")

    app.connect.assert_not_called()
    setupRbacModule.prepareInstallRBAC.assert_not_called()


def test_missing_bundle_is_fatal(app, tmp_path):
    """GIVEN a bundle directory with no kustomization.yaml WHEN setupRBAC runs THEN it exits."""
    emptyDir = tmp_path / "empty"
    emptyDir.mkdir()

    with pytest.raises(SystemExit):
        run(app, str(emptyDir), "-i", "inst1")

    app.connect.assert_not_called()


def test_upgrade_scopes_to_installed_apps(app, tmp_path):
    """GIVEN the upgrade action WHEN setupRBAC runs THEN RBAC is scoped to the installed apps."""
    bundleDir = makeBundle(tmp_path / "upgrade", withManageFoundation=True)

    run(app, bundleDir, "-i", "inst1", "--action", "upgrade")

    setupRbacModule.getInstalledApps.assert_called_once_with(app.dynamicClient, "inst1")
    assert setupRbacModule.prepareInstallRBAC.call_args.kwargs["apps"] == ["manage"]
    assert setupRbacModule.prepareInstallRBAC.call_count == 1


def test_upgrade_from_90x_without_manage_applies_manage_foundation(app, tmp_path):
    """GIVEN a 9.0.x instance without Manage WHEN upgrading THEN the manage-foundation bundle is also applied."""
    bundleDir = makeBundle(tmp_path / "upgrade", withManageFoundation=True)
    setupRbacModule.getMasChannel.return_value = "9.0.x"
    setupRbacModule.getInstalledApps.return_value = ["iot"]
    applied = []
    setupRbacModule.prepareInstallRBAC.side_effect = lambda **kw: applied.append(kw["installRBACDir"])

    run(app, bundleDir, "-i", "inst1", "--action", "upgrade")

    assert applied == [bundleDir, os.path.join(bundleDir, "manage-foundation")]


def test_upgrade_from_90x_with_manage_does_not_apply_manage_foundation(app, tmp_path):
    """GIVEN a 9.0.x instance with Manage WHEN upgrading THEN manage-foundation is not applied."""
    bundleDir = makeBundle(tmp_path / "upgrade", withManageFoundation=True)
    setupRbacModule.getMasChannel.return_value = "9.0.x"

    run(app, bundleDir, "-i", "inst1", "--action", "upgrade")

    assert setupRbacModule.prepareInstallRBAC.call_count == 1


def makeStorageClass(name):
    """Create a mock StorageClass resource."""
    storageClass = MagicMock()
    storageClass.metadata.name = name
    return storageClass


@pytest.mark.parametrize("storageClass", ["ibmc-file-gold-gid", "ibmc-vpc-file-min-iops"])
def test_upgrade_from_90x_with_ibm_cloud_file_storage_applies_db2_norootsquash(app, tmp_path, storageClass):
    """GIVEN Manage Foundation is installed on IBM Cloud File storage WHEN upgrading THEN the db2-norootsquash bundle is also applied."""
    bundleDir = makeBundle(tmp_path / "upgrade", withManageFoundation=True, withDb2NoRootSquash=True)
    setupRbacModule.getMasChannel.return_value = "9.0.x"
    setupRbacModule.getInstalledApps.return_value = ["iot"]
    setupRbacModule.getStorageClasses.return_value = [makeStorageClass("thin"), makeStorageClass(storageClass)]
    applied = []
    setupRbacModule.prepareInstallRBAC.side_effect = lambda **kw: applied.append(kw["installRBACDir"])

    run(app, bundleDir, "-i", "inst1", "--action", "upgrade")

    assert applied == [bundleDir, os.path.join(bundleDir, "manage-foundation"), os.path.join(bundleDir, "db2-norootsquash")]


def test_upgrade_from_90x_without_ibm_cloud_file_storage_does_not_apply_db2_norootsquash(app, tmp_path):
    """GIVEN Manage Foundation is installed on a cluster without IBM Cloud File storage WHEN upgrading THEN db2-norootsquash is not applied."""
    bundleDir = makeBundle(tmp_path / "upgrade", withManageFoundation=True, withDb2NoRootSquash=True)
    setupRbacModule.getMasChannel.return_value = "9.0.x"
    setupRbacModule.getInstalledApps.return_value = ["iot"]
    setupRbacModule.getStorageClasses.return_value = [makeStorageClass("thin"), makeStorageClass("ocs-storagecluster-cephfs")]
    applied = []
    setupRbacModule.prepareInstallRBAC.side_effect = lambda **kw: applied.append(kw["installRBACDir"])

    run(app, bundleDir, "-i", "inst1", "--action", "upgrade")

    assert applied == [bundleDir, os.path.join(bundleDir, "manage-foundation")]


def test_upgrade_without_manage_foundation_does_not_apply_db2_norootsquash(app, tmp_path):
    """GIVEN IBM Cloud File storage but no Manage Foundation install WHEN upgrading THEN db2-norootsquash is not applied."""
    bundleDir = makeBundle(tmp_path / "upgrade", withManageFoundation=True, withDb2NoRootSquash=True)
    setupRbacModule.getStorageClasses.return_value = [makeStorageClass("ibmc-file-gold-gid")]

    run(app, bundleDir, "-i", "inst1", "--action", "upgrade")

    assert setupRbacModule.prepareInstallRBAC.call_count == 1
    setupRbacModule.getStorageClasses.assert_not_called()


def test_must_gather_omits_pipeline_service_account(app, tmp_path):
    """GIVEN the must-gather action WHEN setupRBAC runs THEN no pipeline service account is reported or suggested."""
    bundleDir = makeBundle(tmp_path / "must-gather")

    run(app, bundleDir, "-i", "inst1", "--action", "must-gather")

    summaryLabels = [call.args[0] for call in app.printSummary.call_args_list]
    assert "User Service Account" in summaryLabels
    assert "Pipeline Service Account" not in summaryLabels
    steps = app.printHighlight.call_args.args[0]
    assert "mas-inst1-must-gather-token" in steps[0]
    assert "mas must-gather" in steps[1]
    assert "--service-account" not in steps[1]


def test_must_gather_summary_does_not_mention_a_pipeline(app, tmp_path):
    """GIVEN the must-gather action WHEN setupRBAC runs THEN the summary describes one service account and no pipeline."""
    bundleDir = makeBundle(tmp_path / "must-gather")

    run(app, bundleDir, "-i", "inst1", "--action", "must-gather")

    description = " ".join(app.printDescription.call_args_list[0].args[0])
    assert "service account used to run 'mas must-gather'" in description
    assert "pipeline" not in description


@pytest.mark.parametrize("action", ["install", "upgrade"])
def test_summary_mentions_the_pipeline_for_actions_that_have_one(app, tmp_path, action):
    """GIVEN an action with a pipeline WHEN setupRBAC runs THEN the summary describes the user and the pipeline service accounts."""
    bundleDir = makeBundle(tmp_path / action, withManageFoundation=True)

    run(app, bundleDir, "-i", "inst1", "--action", action)

    description = " ".join(app.printDescription.call_args_list[0].args[0])
    assert f"service accounts used to run 'mas {action}' and the {action} pipeline" in description


def test_must_gather_scopes_to_all_applications(app, tmp_path):
    """GIVEN the must-gather action WHEN setupRBAC runs THEN RBAC is not limited to the installed apps."""
    bundleDir = makeBundle(tmp_path / "must-gather")

    run(app, bundleDir, "-i", "inst1", "--action", "must-gather")

    setupRbacModule.getInstalledApps.assert_not_called()
    assert setupRbacModule.prepareInstallRBAC.call_args.kwargs["apps"] is None


def test_must_gather_skips_missing_namespaces(app, tmp_path):
    """GIVEN the must-gather action WHEN setupRBAC runs THEN bindings in namespaces that do not exist are skipped."""
    bundleDir = makeBundle(tmp_path / "must-gather")

    run(app, bundleDir, "-i", "inst1", "--action", "must-gather")

    assert setupRbacModule.prepareInstallRBAC.call_args.kwargs["skipMissingNamespaces"] is True


@pytest.mark.parametrize("action,expectedSkip", [("install", False), ("upgrade", False), ("uninstall", True), ("must-gather", True)])
def test_missing_namespaces_are_only_skipped_for_uninstall_and_must_gather(app, tmp_path, action, expectedSkip):
    """GIVEN any action WHEN setupRBAC runs THEN namespaces that do not exist are only skipped for uninstall and must-gather."""
    bundleDir = makeBundle(tmp_path / action)

    run(app, bundleDir, "-i", "inst1", "--action", action)

    assert setupRbacModule.prepareInstallRBAC.call_args.kwargs["skipMissingNamespaces"] is expectedSkip


def test_must_gather_with_aiservice_applies_user_manifest(app, tmp_path):
    """GIVEN --aiservice-instance-id WHEN running must-gather THEN user/aiservice.yaml is applied with the ID substituted."""
    bundleDir = makeBundle(tmp_path / "must-gather")
    (tmp_path / "must-gather" / "user").mkdir()
    (tmp_path / "must-gather" / "user" / "aiservice.yaml").write_text("name: {{ aiservice_instance_id }}\n")
    applied = []
    setupRbacModule.prepareInstallRBAC.side_effect = lambda **kw: applied.append(kw)

    run(app, bundleDir, "-i", "inst1", "-a", "ai1", "--action", "must-gather")

    assert len(applied) == 2
    assert applied[1]["installRBACDir"] != bundleDir
    assert applied[1]["skipMissingNamespaces"] is True


def makeMustGatherBundle(tmp_path) -> str:
    """Create a must-gather bundle with the optional dependencies and extra namespace manifests."""
    bundleDir = makeBundle(tmp_path / "must-gather")
    (tmp_path / "must-gather" / "user").mkdir()
    (tmp_path / "must-gather" / "user" / "dependencies.yaml").write_text("name: dependencies\n")
    (tmp_path / "must-gather" / "user" / "extra-namespace.yaml").write_text("namespace: {{ extra_namespace }}\n")
    return bundleDir


def test_must_gather_without_dependencies_applies_only_main_bundle(app, tmp_path):
    """GIVEN no --include-dependencies or --extra-namespaces WHEN running must-gather THEN only the main bundle is applied."""
    bundleDir = makeMustGatherBundle(tmp_path)

    run(app, bundleDir, "-i", "inst1", "--action", "must-gather")

    assert setupRbacModule.prepareInstallRBAC.call_count == 1


def test_must_gather_include_dependencies_applies_dependencies_manifest(app, tmp_path):
    """GIVEN --include-dependencies WHEN running must-gather THEN the dependencies manifest is applied skipping missing namespaces."""
    bundleDir = makeMustGatherBundle(tmp_path)
    applied = []
    setupRbacModule.prepareInstallRBAC.side_effect = lambda **kw: applied.append(
        (open(os.path.join(kw["installRBACDir"], "manifest.yaml")).read() if "manifest.yaml" in os.listdir(kw["installRBACDir"]) else None, kw)
    )

    run(app, bundleDir, "-i", "inst1", "--action", "must-gather", "--include-dependencies")

    assert len(applied) == 2
    assert applied[1][0] == "name: dependencies\n"
    assert applied[1][1]["skipMissingNamespaces"] is True


def test_must_gather_extra_namespaces_applies_a_binding_for_each_namespace(app, tmp_path):
    """GIVEN --extra-namespaces WHEN running must-gather THEN one binding is rendered for each distinct namespace."""
    bundleDir = makeMustGatherBundle(tmp_path)
    applied = []
    setupRbacModule.prepareInstallRBAC.side_effect = lambda **kw: applied.append(
        open(os.path.join(kw["installRBACDir"], "manifest.yaml")).read() if "manifest.yaml" in os.listdir(kw["installRBACDir"]) else None
    )

    run(app, bundleDir, "-i", "inst1", "--action", "must-gather", "--extra-namespaces", "db2u-custom, tenant1,db2u-custom")

    assert applied[1] == "namespace: db2u-custom\n\nnamespace: tenant1\n"


def test_invalid_extra_namespace_is_rejected(app, tmp_path):
    """GIVEN an invalid namespace in --extra-namespaces WHEN setupRBAC runs THEN it exits before connecting to the cluster."""
    bundleDir = makeMustGatherBundle(tmp_path)

    with pytest.raises(SystemExit):
        run(app, bundleDir, "-i", "inst1", "--action", "must-gather", "--extra-namespaces", "ok,Bad_NS")

    app.connect.assert_not_called()
    setupRbacModule.prepareInstallRBAC.assert_not_called()


def test_must_gather_only_flags_are_rejected_for_other_actions(app, tmp_path):
    """GIVEN --include-dependencies WHEN the action is not must-gather THEN setupRBAC exits."""
    bundleDir = makeBundle(tmp_path / "install")

    with pytest.raises(SystemExit):
        run(app, bundleDir, "-i", "inst1", "--include-dependencies")

    setupRbacModule.prepareInstallRBAC.assert_not_called()


def test_install_next_steps_reference_pipeline_service_account(app, tmp_path):
    """GIVEN the install action WHEN setupRBAC finishes THEN next steps point at the pipeline service account."""
    bundleDir = makeBundle(tmp_path / "install")

    run(app, bundleDir, "-i", "inst1")

    steps = app.printHighlight.call_args.args[0]
    assert "mas-inst1-install-token" in steps[0]
    assert "--service-account mas-inst1-install-pipeline" in steps[1]
