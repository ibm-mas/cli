# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
# *****************************************************************************

"""Unit tests for SetupRBACApp."""

from unittest.mock import MagicMock, patch
import pytest

from mas.cli.setup_rbac.app import SetupRBACApp
from mas.cli.setup_rbac.optional_update_rbac import OptionalUpdateManifest


def _make_setup_rbac_app() -> SetupRBACApp:
    app = SetupRBACApp.__new__(SetupRBACApp)
    app._dynClient = MagicMock()
    app.cliRootDir = "/fake/cli/root"
    app.version = "9.9.9"
    app.params = {}
    app.spinner = "dots"
    app.successIcon = "✓"
    app.failureIcon = "✗"
    app.printH1 = MagicMock()
    app.printDescription = MagicMock()
    app.printSummary = MagicMock()
    app.printHighlight = MagicMock()
    app.connect = MagicMock()
    app.fatalError = MagicMock(side_effect=SystemExit(1))
    return app


_PATCH_BASE = "mas.cli.setup_rbac.app"


def test_setup_rbac_update_does_not_require_instance_id():
    """mas setup-rbac --action update runs without -i/--mas-instance-id."""
    app = _make_setup_rbac_app()

    with (
        patch(f"{_PATCH_BASE}.prepareInstallRBAC") as mock_prepare_rbac,
        patch(f"{_PATCH_BASE}.detectOptionalUpdateManifests", return_value=[]),
        patch(f"{_PATCH_BASE}.path.isfile", return_value=True),
        patch(f"{_PATCH_BASE}.Halo"),
    ):
        app.setupRBAC(["--action", "update", "--no-confirm"])

    mock_prepare_rbac.assert_called_once()
    call_kwargs = mock_prepare_rbac.call_args.kwargs
    assert call_kwargs["namespace"] == "mas-pipelines"
    assert call_kwargs["instanceId"] == ""
    assert call_kwargs["apps"] is None


def _summary_for_update(plan):
    """The 'RBAC applied for' value that mas setup-rbac --action update shows for an optional RBAC plan."""
    app = _make_setup_rbac_app()
    app.planOptionalUpdateRBAC = MagicMock(return_value=plan)
    app.applyOptionalUpdateRBAC = MagicMock()

    with patch(f"{_PATCH_BASE}.prepareInstallRBAC"), patch(f"{_PATCH_BASE}.path.isfile", return_value=True), patch(f"{_PATCH_BASE}.Halo"):
        app.setupRBAC(["--action", "update", "--no-confirm"])

    return [call.args[1] for call in app.printSummary.call_args_list if call.args[0] == "RBAC applied for"], app


def test_setup_rbac_update_shows_each_component_once_for_the_optional_rbac_it_applies():
    """Db2 is applied through two manifests and in two namespaces, but is shown once."""
    plan = [
        (OptionalUpdateManifest("db2u.yaml", "IBM Db2 (db2u, other)", component="IBM Db2"), ["a", "b"]),
        (OptionalUpdateManifest("ibm-common-services.yaml", "IBM Common Services (Db2)", component="IBM Db2"), ["c"]),
        (OptionalUpdateManifest("kafka.yaml", "Apache Kafka (strimzi)", component="Apache Kafka"), ["d"]),
        (OptionalUpdateManifest("mongodb.yaml", "MongoDB Community (mongoce)", component="MongoDB"), []),
    ]

    shown, app = _summary_for_update(plan)

    # MongoDB is found but nothing in its manifest can be applied, so it is not shown
    assert shown == ["IBM Db2, Apache Kafka"]
    app.applyOptionalUpdateRBAC.assert_called_once_with("mas-pipelines", plan)


def test_setup_rbac_update_says_none_when_there_is_no_optional_rbac():
    shown, _ = _summary_for_update([])

    assert shown == ["none"]


@pytest.mark.parametrize("action", ["install", "upgrade", "uninstall"])
def test_setup_rbac_requires_instance_id(action):
    """mas setup-rbac fails when -i/--mas-instance-id is omitted for actions that require it."""
    app = _make_setup_rbac_app()

    with pytest.raises(SystemExit):
        app.setupRBAC(["--action", action, "--no-confirm"])

    app.fatalError.assert_called_once_with(f"-i/--mas-instance-id is required for action '{action}'")


def test_setup_rbac_upgrade_scopes_to_instance():
    """mas setup-rbac --action upgrade -i test1 scopes to mas-test1-pipelines."""
    app = _make_setup_rbac_app()

    with (
        patch(f"{_PATCH_BASE}.prepareInstallRBAC") as mock_prepare_rbac,
        patch(f"{_PATCH_BASE}.path.isfile", return_value=True),
        patch(f"{_PATCH_BASE}.getInstalledApps", return_value=["manage", "monitor"]),
        patch(f"{_PATCH_BASE}.getMasChannel", return_value="9.1.0"),
        patch(f"{_PATCH_BASE}.Halo"),
    ):
        app.setupRBAC(["--action", "upgrade", "-i", "test1", "--no-confirm"])

    mock_prepare_rbac.assert_called_once()
    call_kwargs = mock_prepare_rbac.call_args.kwargs
    assert call_kwargs["namespace"] == "mas-test1-pipelines"
    assert call_kwargs["instanceId"] == "test1"
    assert call_kwargs["apps"] == ["manage", "monitor"]
