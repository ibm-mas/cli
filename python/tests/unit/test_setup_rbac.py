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
