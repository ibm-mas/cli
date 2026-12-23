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

"""Unit tests for InstallApp.configCP4D auto-detection of the CP4D version for master catalogs."""

from unittest.mock import MagicMock, patch

from mas.cli.install.app import InstallApp


def _make_app(dev_mode: bool, catalog: str, cpd_version: str = "") -> InstallApp:
    """Build a minimal InstallApp instance for configCP4D tests."""
    app = InstallApp.__new__(InstallApp)
    app.devMode = dev_mode
    app.noConfirm = True
    app.architecture = "amd64"
    app.catalogOptions = ["v9-241205-amd64"]
    app.params = {"mas_catalog_version": catalog, "cpd_product_version": cpd_version}
    app.fatalError = MagicMock()
    app.promptForString = MagicMock()
    app.printDescription = MagicMock()
    return app


@patch("mas.cli.install.app.getCatalog", return_value={"cpd_product_version_default": "5.3.1"})
@patch("mas.cli.install.app.getNewestCatalogTag", return_value="v9-241205-amd64")
def test_dev_mode_master_catalog_autodetects_cp4d_version(mock_newest, mock_get_catalog):
    """Test that a dev-mode master catalog resolves the CP4D version from the newest catalog.

    GIVEN dev mode, a v9-master catalog and no --cp4d-version
    WHEN configCP4D runs
    THEN cpd_product_version is taken from the newest known catalog for the architecture.
    """
    app = _make_app(True, "v9-master-amd64")

    app.configCP4D()

    mock_newest.assert_called_once_with("amd64")
    mock_get_catalog.assert_called_once_with("v9-241205-amd64")
    assert app.getParam("cpd_product_version") == "5.3.1"
    assert app.deployCP4D is True
    app.fatalError.assert_not_called()


@patch("mas.cli.install.app.getCatalog")
@patch("mas.cli.install.app.getNewestCatalogTag")
def test_dev_mode_master_catalog_keeps_explicit_cp4d_version(mock_newest, mock_get_catalog):
    """Test that an explicit --cp4d-version wins over auto-detection.

    GIVEN dev mode, a v9-master catalog and an explicit cpd_product_version
    WHEN configCP4D runs
    THEN the explicit version is kept and no catalog lookup happens.
    """
    app = _make_app(True, "v9-master-amd64", "5.2.0")

    app.configCP4D()

    mock_newest.assert_not_called()
    mock_get_catalog.assert_not_called()
    assert app.getParam("cpd_product_version") == "5.2.0"


@patch("mas.cli.install.app.getCatalog")
@patch("mas.cli.install.app.getNewestCatalogTag")
def test_non_master_custom_catalog_still_requires_cp4d_version(mock_newest, mock_get_catalog):
    """Test that other unknown catalogs are not auto-detected.

    GIVEN dev mode, a custom non-master catalog tag and no --cp4d-version with --no-confirm
    WHEN configCP4D runs
    THEN fatalError is called and no catalog lookup happens.
    """
    app = _make_app(True, "v9-custom-amd64")

    app.configCP4D()

    mock_newest.assert_not_called()
    mock_get_catalog.assert_not_called()
    app.fatalError.assert_called_once()


@patch("mas.cli.install.app.getCatalog")
@patch("mas.cli.install.app.getNewestCatalogTag")
def test_non_dev_mode_master_catalog_is_not_autodetected(mock_newest, mock_get_catalog):
    """Test that auto-detection only applies in dev mode.

    GIVEN non-dev mode, a v9-master catalog and no --cp4d-version with --no-confirm
    WHEN configCP4D runs
    THEN fatalError is called and no catalog lookup happens.
    """
    app = _make_app(False, "v9-master-amd64")

    app.configCP4D()

    mock_newest.assert_not_called()
    mock_get_catalog.assert_not_called()
    app.fatalError.assert_called_once()
