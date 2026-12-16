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

import pytest

from mas.cli.setup_rbac import app as setupRbacModule
from mas.cli.setup_rbac.app import SetupRBACApp


def makeBundle(root, withAIService=False, withManageFoundation=False) -> str:
    """Create a minimal RBAC bundle below root and return its path."""
    root.mkdir(parents=True)
    (root / "kustomization.yaml").write_text("resources: []\n")
    if withAIService:
        (root / "pipeline").mkdir()
        (root / "pipeline" / "aiservice.yaml").write_text("name: {{ aiservice_instance_id }}\n")
    if withManageFoundation:
        (root / "manage-foundation").mkdir()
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

    assert applied == [bundleDir, f"{bundleDir}/manage-foundation"]


def test_upgrade_from_90x_with_manage_does_not_apply_manage_foundation(app, tmp_path):
    """GIVEN a 9.0.x instance with Manage WHEN upgrading THEN manage-foundation is not applied."""
    bundleDir = makeBundle(tmp_path / "upgrade", withManageFoundation=True)
    setupRbacModule.getMasChannel.return_value = "9.0.x"

    run(app, bundleDir, "-i", "inst1", "--action", "upgrade")

    assert setupRbacModule.prepareInstallRBAC.call_count == 1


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


def test_install_next_steps_reference_pipeline_service_account(app, tmp_path):
    """GIVEN the install action WHEN setupRBAC finishes THEN next steps point at the pipeline service account."""
    bundleDir = makeBundle(tmp_path / "install")

    run(app, bundleDir, "-i", "inst1")

    steps = app.printHighlight.call_args.args[0]
    assert "mas-inst1-install-token" in steps[0]
    assert "--service-account mas-inst1-install-pipeline" in steps[1]
