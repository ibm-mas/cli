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
Unit tests for the --db2u-kind flag on the install command.

The flag selects the Db2 Custom Resource kind deployed by the Db2 role
(Db2uCluster or Db2uInstance).  Before #2650 the non-interactive non-dev
path unconditionally overwrote the param with db2ucluster, so an explicit
--db2u-kind db2uinstance never reached the pipeline, and the parser accepted
any string.  These tests cover the parser surface, the defaulting logic in
setDB2DefaultKind (an explicit choice must survive, an unset param defaults
to db2ucluster), and the non-interactive command round-trip.
"""

import shlex

import pytest

from mas.cli.install.app import InstallApp
from mas.cli.install.argParser import installArgParser
from mas.cli.install.params import optionalParams

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_app(params=None) -> InstallApp:
    """Build a minimal InstallApp instance with real param get/set helpers."""
    app = InstallApp.__new__(InstallApp)
    app.params = params or {}
    return app


# Minimal wizard state for buildCommand, mirroring the harness in
# test_install_arg_builder.py (db2u_kind only renders when a universal Db2
# install action is configured)
COMMAND_PARAMS = {
    "mas_catalog_version": "9.2.x",
    "mas_channel": "9.2.x",
    "mas_instance_id": "inst1",
    "mas_workspace_id": "ws1",
    "mas_workspace_name": "My Workspace",
    "storage_class_rwo": "rwo-sc",
    "storage_class_rwx": "rwx-sc",
    "dro_contact_email": "admin@example.com",
    "dro_contact_firstname": "Ada",
    "dro_contact_lastname": "Lovelace",
    "db2_action_system": "install",
}

COMMAND_ATTRS = {
    "operationalMode": 1,
    "mas_admin_mode": "",
    "devMode": False,
    "skipGrafanaInstall": False,
    "useCliDigest": False,
    "cliDigest": None,
    "localConfigDir": None,
    "podTemplatesKeyword": None,
    "manualCertsDir": None,
    "pipelineStorageClass": "pipeline-sc",
    "pipelineStorageAccessMode": "ReadWriteMany",
    "slsLicenseFileLocal": None,
    "db2LicenseFileLocal": None,
    "facilitiesPropertiesFileLocal": None,
    "aiserviceTenantSchedulingConfigFileLocal": None,
    "aiserviceTenantOperatorConfigFileLocal": None,
    "installAssist": False,
    "installIoT": False,
    "installMonitor": False,
    "installManage": False,
    "installOptimizer": False,
    "installPredict": False,
    "installInspection": False,
    "installFacilities": False,
    "installAIService": False,
    "installMcpi": False,
    "installArcgis": False,
}


def make_command_app(params=None) -> InstallApp:
    """Build a minimal InstallApp whose state buildCommand can render."""
    app = InstallApp.__new__(InstallApp)
    app.params = dict(COMMAND_PARAMS)
    app.params.update(params or {})
    for key, value in COMMAND_ATTRS.items():
        setattr(app, key, value)
    return app


# ---------------------------------------------------------------------------
# Parser surface
# ---------------------------------------------------------------------------


class TestInstallDb2uKindFlag:
    """Tests for the --db2u-kind flag choices."""

    @pytest.mark.parametrize("kind", ["db2ucluster", "db2uinstance"])
    def test_kind_accepts_valid_choices(self, kind):
        args = installArgParser.parse_args(["--db2u-kind", kind])
        assert args.db2u_kind == kind

    def test_kind_rejects_invalid_choice(self):
        with pytest.raises(SystemExit):
            installArgParser.parse_args(["--db2u-kind", "banana"])

    def test_kind_rejects_role_internal_values(self):
        """The db2 role's internal 'rotate' kind must not be exposed via the CLI."""
        with pytest.raises(SystemExit):
            installArgParser.parse_args(["--db2u-kind", "rotate"])

    def test_kind_defaults_to_none(self):
        args = installArgParser.parse_args([])
        assert args.db2u_kind is None

    def test_kind_is_optional_pipelinerun_param(self):
        """The param flows through the optionalParams passthrough when set."""
        assert "db2u_kind" in optionalParams


# ---------------------------------------------------------------------------
# Defaulting logic
# ---------------------------------------------------------------------------


class TestInstallDb2uKindDefault:
    """Tests for the non-dev mode defaulting in Db2SettingsMixin.setDB2DefaultKind."""

    def test_explicit_choice_is_preserved(self):
        """GIVEN the user selected db2uinstance via --db2u-kind
        WHEN setDB2DefaultKind runs (non-dev mode)
        THEN the explicit choice is not overridden with db2ucluster
        """
        app = make_app({"db2u_kind": "db2uinstance"})
        app.setDB2DefaultKind()
        assert app.getParam("db2u_kind") == "db2uinstance"

    def test_unset_kind_defaults_to_db2ucluster(self):
        """GIVEN no kind was selected
        WHEN setDB2DefaultKind runs (non-dev mode)
        THEN the param defaults to db2ucluster
        """
        app = make_app()
        app.setDB2DefaultKind()
        assert app.getParam("db2u_kind") == "db2ucluster"


# ---------------------------------------------------------------------------
# Non-interactive command round-trip
# ---------------------------------------------------------------------------


class TestInstallDb2uKindCommand:
    """Tests for the generated non-interactive install command."""

    def test_command_carries_explicit_kind(self):
        """GIVEN a universal Db2 install with an explicit db2uinstance kind
        WHEN the non-interactive command is generated
        THEN the --db2u-kind flag carries the choice so the run is repeatable
        """
        app = make_command_app({"db2u_kind": "db2uinstance"})
        command = app.buildCommand()

        assert "--db2u-kind db2uinstance" in command

    def test_command_round_trips_through_the_parser(self):
        """GIVEN a generated command carrying --db2u-kind db2uinstance
        WHEN it is re-parsed by the real install parser
        THEN the flag value round-trips
        """
        app = make_command_app({"db2u_kind": "db2uinstance"})
        commandLines = [line for line in app.buildCommand().splitlines() if not line.startswith("export ")]
        command = "\n".join(commandLines).replace(" \\\n", " ").replace("\\\n", " ")
        tokens = shlex.split(command)
        assert tokens[:2] == ["mas", "install"]

        args = installArgParser.parse_args(tokens[2:])
        assert args.db2u_kind == "db2uinstance"

    def test_command_omits_default_kind(self):
        """GIVEN no kind was selected (default db2ucluster applies later)
        WHEN the non-interactive command is generated
        THEN the --db2u-kind flag does not appear
        """
        app = make_command_app({})
        command = app.buildCommand()

        assert "--db2u-kind" not in command
