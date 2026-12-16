# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

"""Tests for locating the install RBAC bundle (source checkout and container image)."""

import logging
from pathlib import Path

import pytest

from mas.cli import cli
from mas.cli.cli import BaseApp


def makeBundle(root: Path) -> str:
    """Create a minimal install RBAC bundle below root.

    Args:
        root (Path): Directory to populate.

    Returns:
        str: The bundle directory.
    """
    root.mkdir(parents=True)
    (root / "kustomization.yaml").write_text("resources: []\n")
    return str(root)


@pytest.fixture
def app(tmp_path, monkeypatch):
    """Create a BaseApp with an isolated CLI root and container location."""
    monkeypatch.setattr(cli, "CONTAINER_INSTALL_RBAC_DIR", str(tmp_path / "container" / "rbac" / "install"))
    monkeypatch.setattr(cli, "CONTAINER_UPGRADE_RBAC_DIR", str(tmp_path / "container" / "rbac" / "upgrade"))
    monkeypatch.setattr(cli, "CONTAINER_MUST_GATHER_RBAC_DIR", str(tmp_path / "container" / "rbac" / "must-gather"))
    instance = BaseApp.__new__(BaseApp)
    instance.cliRootDir = str(tmp_path / "root")
    return instance


def test_find_install_rbac_dir_prefers_source_tree(app, tmp_path, caplog):
    """Test that the source tree bundle is used without any warning or error.

    GIVEN a bundle in both the source tree and the container location
    WHEN _findInstallRBACDir() is called
    THEN the source tree bundle is returned and nothing at WARNING or above is logged.
    """
    expected = makeBundle(tmp_path / "root" / "rbac" / "install")
    makeBundle(tmp_path / "container" / "rbac" / "install")

    with caplog.at_level(logging.DEBUG, logger="mas.cli.cli"):
        result = app._findInstallRBACDir()

    assert result == expected
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_find_install_rbac_dir_container_fallback_is_silent(app, tmp_path, caplog):
    """Test that finding the bundle in the container image does not log an error.

    GIVEN a bundle only in the container location
    WHEN _findInstallRBACDir() is called
    THEN the container bundle is returned and nothing at WARNING or above is logged.
    """
    expected = makeBundle(tmp_path / "container" / "rbac" / "install")

    with caplog.at_level(logging.DEBUG, logger="mas.cli.cli"):
        result = app._findInstallRBACDir()

    assert result == expected
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_find_install_rbac_dir_missing_everywhere_warns(app, tmp_path, caplog):
    """Test that a bundle missing from every location produces a single warning.

    GIVEN no bundle in any location
    WHEN _findInstallRBACDir() is called
    THEN the container default is returned and one WARNING listing every searched path is logged.
    """
    with caplog.at_level(logging.DEBUG, logger="mas.cli.cli"):
        result = app._findInstallRBACDir()

    warnings = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert result == str(tmp_path / "container" / "rbac" / "install")
    assert len(warnings) == 1
    assert warnings[0].levelno == logging.WARNING
    assert str(tmp_path / "root" / "rbac" / "install") in warnings[0].getMessage()
    assert str(tmp_path / "container" / "rbac" / "install") in warnings[0].getMessage()


def test_find_upgrade_rbac_dir_prefers_source_tree(app, tmp_path, caplog):
    """Test that the source tree upgrade bundle is used without any warning or error."""
    expected = makeBundle(tmp_path / "root" / "rbac" / "upgrade")
    makeBundle(tmp_path / "container" / "rbac" / "upgrade")

    with caplog.at_level(logging.DEBUG, logger="mas.cli.cli"):
        result = app._findUpgradeRBACDir()

    assert result == expected
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_find_upgrade_rbac_dir_container_fallback_is_silent(app, tmp_path, caplog):
    """Test that finding the upgrade bundle in the container image does not log an error."""
    expected = makeBundle(tmp_path / "container" / "rbac" / "upgrade")

    with caplog.at_level(logging.DEBUG, logger="mas.cli.cli"):
        result = app._findUpgradeRBACDir()

    assert result == expected
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_find_upgrade_rbac_dir_missing_everywhere_warns(app, tmp_path, caplog):
    """Test that an upgrade bundle missing from every location produces a single warning."""
    with caplog.at_level(logging.DEBUG, logger="mas.cli.cli"):
        result = app._findUpgradeRBACDir()

    warnings = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert result == str(tmp_path / "container" / "rbac" / "upgrade")
    assert len(warnings) == 1
    assert warnings[0].levelno == logging.WARNING
    assert str(tmp_path / "root" / "rbac" / "upgrade") in warnings[0].getMessage()
    assert str(tmp_path / "container" / "rbac" / "upgrade") in warnings[0].getMessage()


def test_find_must_gather_rbac_dir_prefers_source_tree(app, tmp_path, caplog):
    """Test that the source tree must-gather bundle is used without any warning or error."""
    expected = makeBundle(tmp_path / "root" / "rbac" / "must-gather")
    makeBundle(tmp_path / "container" / "rbac" / "must-gather")

    with caplog.at_level(logging.DEBUG, logger="mas.cli.cli"):
        result = app._findMustGatherRBACDir()

    assert result == expected
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_find_must_gather_rbac_dir_container_fallback_is_silent(app, tmp_path, caplog):
    """Test that finding the must-gather bundle in the container image does not log an error."""
    expected = makeBundle(tmp_path / "container" / "rbac" / "must-gather")

    with caplog.at_level(logging.DEBUG, logger="mas.cli.cli"):
        result = app._findMustGatherRBACDir()

    assert result == expected
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_find_must_gather_rbac_dir_missing_everywhere_warns(app, tmp_path, caplog):
    """Test that a must-gather bundle missing from every location produces a single warning."""
    with caplog.at_level(logging.DEBUG, logger="mas.cli.cli"):
        result = app._findMustGatherRBACDir()

    warnings = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert result == str(tmp_path / "container" / "rbac" / "must-gather")
    assert len(warnings) == 1
    assert warnings[0].levelno == logging.WARNING
    assert str(tmp_path / "root" / "rbac" / "must-gather") in warnings[0].getMessage()
    assert str(tmp_path / "container" / "rbac" / "must-gather") in warnings[0].getMessage()
