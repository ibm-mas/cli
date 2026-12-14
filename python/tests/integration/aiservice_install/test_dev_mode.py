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

from unittest import mock
from utils import InstallTestConfig, run_aiservice_install_test
import sys
import os
import pytest
from mas.cli.install.catalogs import supportedCatalogs
from mas.devops.data import getCatalog, NoSuchCatalogError

# Add test directory to path for utils import
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))


def test_aiservice_install_master_no_dev_mode(tmpdir):
    """Test expected NoSuchCatalogError is raised when using master catalog without dev mode"""

    # Define prompt handlers with expected patterns and responses
    prompt_handlers = {
        # 1. Cluster connection
        ".*Proceed with this cluster?.*": lambda msg: "y",
        # 2. Install flavour (advanced options)
        ".*Show advanced installation options.*": lambda msg: "n",
        # 3. Catalog selection
        ".*Select catalog.*": lambda msg: "v9-master-amd64",
    }

    # Create test configuration with no existing catalog
    config = InstallTestConfig(
        prompt_handlers=prompt_handlers,
        current_catalog=None,  # No catalog installed
        architecture="amd64",
        is_sno=False,
        is_airgap=False,
        storage_class_name="nfs-client",
        storage_provider="nfs",
        storage_provider_name="NFS Client",
        ocp_version="4.18.0",
        timeout_seconds=30,
    )

    # Run the test and expect NoSuchCatalogError to be raised
    with pytest.raises(NoSuchCatalogError):
        run_aiservice_install_test(tmpdir, config)


def test_aiservice_install_master_dev_mode(tmpdir):
    """Test interactive aiservice installation when no catalog is installed with --dev-mode flag."""

    # Define prompt handlers with expected patterns and responses
    prompt_handlers = {
        # 1. Cluster connection
        ".*Proceed with this cluster?.*": lambda msg: "y",
        # 2. Install flavour (advanced options)
        ".*Show advanced installation options.*": lambda msg: "n",
        # 3. Catalog selection
        ".*Select catalog.*": lambda msg: "v9-master-amd64",
        ".*Custom channel for AI Service.*": lambda msg: "9.1.x-dev",
        # 4. Storage classes
        ".*Use the auto-detected storage classes.*": lambda msg: "y",
        # 5. SLS configuration
        ".*>License file<.*": lambda msg: f"{tmpdir}/authorized_entitlement.lic",
        ".*>Db2 License file<.*": lambda msg: "",
        # 6. DRO configuration
        ".*Contact e-mail address.*": lambda msg: "maximo@ibm.com",
        ".*Contact first name.*": lambda msg: "Test",
        ".*Contact last name.*": lambda msg: "Test",
        # 7. ICR & Artifactory credentials
        ".*IBM entitlement key.*": lambda msg: "testEntitlementKey",
        ".*Artifactory username.*": lambda msg: "testUsername",
        ".*Artifactory token.*": lambda msg: "testToken",
        # 8. AI Service Instance configuration
        ".*Instance ID.*": lambda msg: "testinst",
        # 9. Operational mode
        ".*Operational Mode.*": lambda msg: "1",
        # 10. Storage Configuration (dev mode always offers Ceph (ODF); answer n to use external S3)
        ".*Install Ceph.*": lambda msg: "n",
        ".*Storage access key.*": lambda msg: "testAccessKey",
        ".*Storage secret key.*": lambda msg: "testSecretKey",
        ".*Storage host.*": lambda msg: "minio-service.minio.svc",
        ".*Storage port.*": lambda msg: "80",
        ".*Storage ssl.*": lambda msg: "false",
        ".*Storage region.*": lambda msg: "",
        ".*Storage bucket prefix.*": lambda msg: "test",
        ".*Storage tenants bucket.*": lambda msg: "km-tenants",
        ".*Storage templates bucket.*": lambda msg: "km-templates",
        # 11. Tenant Settings
        ".*Entitlement end date.*": lambda msg: "2027-02-16",
        # 12. WatsonX Integration
        ".*Watsonxai api key.*": lambda msg: "testWxApiKey",
        ".*Watsonxai machine learning url.*": lambda msg: "https://us-south.ml.cloud.ibm.com",
        ".*Watsonxai project id.*": lambda msg: "testProjectId",
        ".*Does the Watsonxai AI use a self-signed certificate.*": lambda msg: "n",
        ".*Watsonxai Deployment ID.*": lambda msg: "",
        ".*Watsonxai Space ID.*": lambda msg: "",
        # 13. RSL Integration
        ".*Does the RSL API use a self-signed certificate.*": lambda msg: "n",
        # 14. Database configuration
        ".*Do you want to use an external database.*": lambda msg: "n",
        # 15. MongoDB configuration
        ".*Create MongoDb cluster.*": lambda msg: "y",
        # 16. Final confirmation
        ".*Proceed with these settings.*": lambda msg: "y",
    }

    # Create test configuration with no existing catalog and --dev-mode flag
    config = InstallTestConfig(
        prompt_handlers=prompt_handlers,
        current_catalog=None,  # No catalog installed
        architecture="amd64",
        is_sno=False,
        is_airgap=False,
        storage_class_name="nfs-client",
        storage_provider="nfs",
        storage_provider_name="NFS Client",
        ocp_version="4.18.0",
        timeout_seconds=30,
        argv=["--dev-mode"],
    )

    # Run the test
    run_aiservice_install_test(tmpdir, config)


def test_aiservice_install_master_dev_mode_existing_catalog(tmpdir):
    """Test interactive aiservice installation with existing catalog and --dev-mode flag."""

    # Define prompt handlers with expected patterns and responses
    prompt_handlers = {
        # 1. Cluster connection
        ".*Proceed with this cluster?.*": lambda msg: "y",
        # 2. Install flavour (advanced options)
        ".*Show advanced installation options.*": lambda msg: "n",
        # 3. Catalog selection (catalog already exists, so it shows the existing one)
        ".*Select catalog source.*": lambda msg: "v9-master-amd64",
        ".*Custom channel for AI Service.*": lambda msg: "9.1.x-dev",
        # 4. Storage classes
        ".*Use the auto-detected storage classes.*": lambda msg: "y",
        # 5. SLS configuration
        ".*>License file<.*": lambda msg: f"{tmpdir}/authorized_entitlement.lic",
        ".*>Db2 License file<.*": lambda msg: "",
        # 6. DRO configuration
        ".*Contact e-mail address.*": lambda msg: "maximo@ibm.com",
        ".*Contact first name.*": lambda msg: "Test",
        ".*Contact last name.*": lambda msg: "Test",
        # 7. ICR & Artifactory credentials
        ".*IBM entitlement key.*": lambda msg: "testEntitlementKey",
        ".*Artifactory username.*": lambda msg: "testUsername",
        ".*Artifactory token.*": lambda msg: "testToken",
        # 8. AI Service Instance configuration
        ".*Instance ID.*": lambda msg: "testinst",
        # 9. Operational mode
        ".*Operational Mode.*": lambda msg: "1",
        # 10. Storage Configuration (dev mode always offers Ceph (ODF); answer n to use external S3)
        ".*Install Ceph.*": lambda msg: "n",
        ".*Storage access key.*": lambda msg: "testAccessKey",
        ".*Storage secret key.*": lambda msg: "testSecretKey",
        ".*Storage host.*": lambda msg: "minio-service.minio.svc",
        ".*Storage port.*": lambda msg: "80",
        ".*Storage ssl.*": lambda msg: "false",
        ".*Storage region.*": lambda msg: "",
        ".*Storage bucket prefix.*": lambda msg: "test",
        ".*Storage tenants bucket.*": lambda msg: "km-tenants",
        ".*Storage templates bucket.*": lambda msg: "km-templates",
        # 11. Tenant Settings
        ".*Entitlement end date.*": lambda msg: "2027-02-16",
        # 12. WatsonX Integration
        ".*Watsonxai api key.*": lambda msg: "testWxApiKey",
        ".*Watsonxai machine learning url.*": lambda msg: "https://us-south.ml.cloud.ibm.com",
        ".*Watsonxai project id.*": lambda msg: "testProjectId",
        ".*Does the Watsonxai AI use a self-signed certificate.*": lambda msg: "n",
        ".*Watsonxai Deployment ID.*": lambda msg: "",
        ".*Watsonxai Space ID.*": lambda msg: "",
        # 13. RSL Integration
        ".*Does the RSL API use a self-signed certificate.*": lambda msg: "n",
        # 14. Database configuration
        ".*Do you want to use an external database.*": lambda msg: "n",
        # 15. MongoDB configuration
        ".*Create MongoDb cluster.*": lambda msg: "y",
        # 16. Final confirmation
        ".*Proceed with these settings.*": lambda msg: "y",
    }

    # Create test configuration with existing catalog and --dev-mode flag
    config = InstallTestConfig(
        prompt_handlers=prompt_handlers,
        current_catalog={"catalogId": "v9-master-amd64"},
        architecture="amd64",
        is_sno=False,
        is_airgap=False,
        storage_class_name="nfs-client",
        storage_provider="nfs",
        storage_provider_name="NFS Client",
        ocp_version="4.18.0",
        timeout_seconds=30,
        argv=["--dev-mode"],
    )

    # Run the test
    run_aiservice_install_test(tmpdir, config)


def test_aiservice_install_master_dev_mode_non_interactive(tmpdir):
    """Test non-interactive aiservice installation when no catalog is installed with --dev-mode flag."""

    # Define prompt handlers with expected patterns and responses
    prompt_handlers = {}

    # Create test configuration with no existing catalog and --dev-mode flag
    config = InstallTestConfig(
        prompt_handlers=prompt_handlers,
        current_catalog=None,  # No catalog installed
        architecture="amd64",
        is_sno=False,
        is_airgap=False,
        storage_class_name="nfs-client",
        storage_provider="nfs",
        storage_provider_name="NFS Client",
        ocp_version="4.18.0",
        timeout_seconds=30,
        argv=[
            "--dev-mode",
            "--artifactory-username",
            "ARTIFACTORY_USERNAME",
            "--artifactory-token",
            "ARTIFACTORY_TOKEN",
            "--mas-catalog-version",
            "v9-master-amd64",
            "--aiservice-instance-id",
            "testinst",
            "--aiservice-channel",
            "9.1.x-dev",
            "--storage-class-rwx",
            "nfs-client",
            "--storage-class-rwo",
            "nfs-client",
            "--storage-pipeline",
            "nfs-client",
            "--storage-accessmode",
            "ReadWriteMany",
            "--ibm-entitlement-key",
            "IBM_ENTITLEMENT_KEY",
            "--license-file",
            f"{tmpdir}/authorized_entitlement.lic",
            "--contact-email",
            "maximo@ibm.com",
            "--contact-firstname",
            "Test",
            "--contact-lastname",
            "Test",
            "--dro-namespace",
            "redhat-marketplace",
            "--mongodb-namespace",
            "mongoce",
            "--install-ceph",
            "--tenant-entitlement-type",
            "standard",
            "--tenant-entitlement-start-date",
            "2026-02-16",
            "--tenant-entitlement-end-date",
            "2027-02-16",
            "--watsonxai-apikey",
            "testWxApiKey",
            "--watsonxai-url",
            "https://us-south.ml.cloud.ibm.com",
            "--watsonxai-project-id",
            "testProjectId",
            "--accept-license",
            "--no-confirm",
            "--skip-pre-check",
        ],
    )
    # Run the test
    run_aiservice_install_test(tmpdir, config)


# S3 storage choices: MinIO (catalog without Ceph), Ceph (catalog with Ceph) and external S3 in both cases
# -----------------------------------------------------------------------------
CATALOG = supportedCatalogs["amd64"][1]

S3_ANSWERS = {
    ".*Storage access key.*": lambda msg: "testAccessKey",
    ".*Storage secret key.*": lambda msg: "testSecretKey",
    ".*Storage host.*": lambda msg: "s3.example.com",
    ".*Storage port.*": lambda msg: "443",
    ".*Storage ssl.*": lambda msg: "true",
    ".*Storage region.*": lambda msg: "",
    ".*Storage bucket prefix.*": lambda msg: "test",
    ".*Storage tenants bucket.*": lambda msg: "km-tenants",
    ".*Storage templates bucket.*": lambda msg: "km-templates",
}


def catalogWithoutCeph(catalogId):
    """The catalog data of the installed mas-devops, with the Ceph field removed."""
    catalog = dict(getCatalog(catalogId))
    catalog.pop("aiservice_s3_provider_default", None)
    return catalog


def catalogWithCeph(catalogId):
    """The catalog data of the installed mas-devops, with the Ceph field a v9-261105-amd64 catalog has."""
    catalog = dict(getCatalog(catalogId))
    catalog["aiservice_s3_provider_default"] = "ceph"
    return catalog


def interactiveHandlers(tmpdir, storageAnswers):
    return {
        ".*Proceed with this cluster?.*": lambda msg: "y",
        ".*Show advanced installation options.*": lambda msg: "n",
        ".*Select release.*": lambda msg: "9.1",
        ".*Do you accept the license terms.*": lambda msg: "y",
        ".*Use the auto-detected storage classes.*": lambda msg: "y",
        ".*>License file<.*": lambda msg: f"{tmpdir}/authorized_entitlement.lic",
        ".*>Db2 License file<.*": lambda msg: "",
        ".*Contact e-mail address.*": lambda msg: "maximo@ibm.com",
        ".*Contact first name.*": lambda msg: "Test",
        ".*Contact last name.*": lambda msg: "Test",
        ".*IBM entitlement key.*": lambda msg: "testEntitlementKey",
        ".*Instance ID.*": lambda msg: "testinst",
        ".*Operational Mode.*": lambda msg: "1",
        **storageAnswers,
        ".*Entitlement end date.*": lambda msg: "2027-02-16",
        ".*Watsonxai api key.*": lambda msg: "testWxApiKey",
        ".*Watsonxai machine learning url.*": lambda msg: "https://us-south.ml.cloud.ibm.com",
        ".*Watsonxai project id.*": lambda msg: "testProjectId",
        ".*Does the Watsonxai AI use a self-signed certificate.*": lambda msg: "n",
        ".*Watsonxai Deployment ID.*": lambda msg: "",
        ".*Watsonxai Space ID.*": lambda msg: "",
        ".*Does the RSL API use a self-signed certificate.*": lambda msg: "n",
        ".*Do you want to use an external database.*": lambda msg: "n",
        ".*Create MongoDb cluster.*": lambda msg: "y",
        ".*Proceed with these settings.*": lambda msg: "y",
    }


def runInteractive(tmpdir, storageAnswers, ceph):
    tmpdir.join("authorized_entitlement.lic").write("testLicense")
    config = InstallTestConfig(
        prompt_handlers=interactiveHandlers(tmpdir, storageAnswers),
        current_catalog={"catalogId": CATALOG},
        timeout_seconds=30,
    )
    side_effect = catalogWithCeph if ceph else catalogWithoutCeph
    with mock.patch("mas.cli.aiservice.install.app.getCatalog", side_effect=side_effect):
        return run_aiservice_install_test(tmpdir, config)


def test_interactive_minio_on_catalog_without_ceph(tmpdir):
    """MinIO is offered and installed when the catalog has no Ceph support"""
    app = runInteractive(
        tmpdir,
        {
            ".*Install Minio.*": lambda msg: "y",
            ".*minio root username.*": lambda msg: "minioUser",
            ".*minio root password.*": lambda msg: "minioPassword",
        },
        ceph=False,
    )
    assert app.getParam("minio_root_user") == "minioUser"
    assert app.getParam("install_ceph") != "true"


def test_interactive_external_s3_when_minio_declined(tmpdir):
    """Answering no to MinIO leads to external S3 questions"""
    app = runInteractive(tmpdir, {".*Install Minio.*": lambda msg: "n", **S3_ANSWERS}, ceph=False)
    assert app.getParam("aiservice_s3_host") == "s3.example.com"
    assert app.getParam("aiservice_s3_accesskey") == "testAccessKey"
    assert app.getParam("minio_root_user") == ""
    assert app.getParam("install_ceph") != "true"


def test_interactive_ceph_on_catalog_with_ceph(tmpdir):
    """Ceph (ODF) is offered instead of MinIO and sets install_ceph when the catalog supports it"""
    app = runInteractive(tmpdir, {".*Install Ceph.*": lambda msg: "y"}, ceph=True)
    assert app.getParam("install_ceph") == "true"
    assert app.getParam("minio_root_user") == ""
    assert app.getParam("aiservice_s3_tenants_bucket") == "km-tenants"
    assert app.getParam("aiservice_s3_templates_bucket") == "km-templates"


def test_interactive_external_s3_when_ceph_declined(tmpdir):
    """Answering no to Ceph leads to external S3 questions"""
    app = runInteractive(tmpdir, {".*Install Ceph.*": lambda msg: "n", **S3_ANSWERS}, ceph=True)
    assert app.getParam("aiservice_s3_host") == "s3.example.com"
    assert app.getParam("install_ceph") != "true"
    assert app.getParam("minio_root_user") == ""


BASE_ARGV = [
    "--mas-catalog-version",
    "v9-250828-amd64",
    "--ibm-entitlement-key",
    "testEntitlementKey",
    "--aiservice-instance-id",
    "testinst",
    "--storage-class-rwo",
    "nfs-client",
    "--storage-class-rwx",
    "nfs-client",
    "--storage-pipeline",
    "nfs-client",
    "--storage-accessmode",
    "ReadWriteMany",
    "--aiservice-channel",
    "9.1.x",
    "--contact-email",
    "maximo@ibm.com",
    "--contact-firstname",
    "Test",
    "--contact-lastname",
    "Test",
    "--watsonxai-apikey",
    "testWxApiKey",
    "--watsonxai-url",
    "https://us-south.ml.cloud.ibm.com",
    "--watsonxai-project-id",
    "testProjectId",
    "--tenant-entitlement-type",
    "standard",
    "--tenant-entitlement-start-date",
    "2026-02-16",
    "--tenant-entitlement-end-date",
    "2027-02-16",
    "--accept-license",
    "--no-confirm",
    "--skip-pre-check",
]

EXTERNAL_S3_ARGV = [
    "--s3-accesskey",
    "testAccessKey",
    "--s3-secretkey",
    "testSecretKey",
    "--s3-host",
    "s3.example.com",
    "--s3-port",
    "443",
    "--s3-ssl",
    "true",
    "--s3-region",
    "us-east-1",
    "--s3-bucket-prefix",
    "s3-",
    "--s3-tenants-bucket",
    "km-tenants",
    "--s3-templates-bucket",
    "km-templates",
]


def runNonInteractive(tmpdir, storageArgv):
    tmpdir.join("authorized_entitlement.lic").write("testLicense")
    config = InstallTestConfig(
        prompt_handlers={},
        current_catalog={"catalogId": CATALOG},
        timeout_seconds=30,
        argv=BASE_ARGV + ["--license-file", f"{tmpdir}/authorized_entitlement.lic"] + storageArgv,
    )
    return run_aiservice_install_test(tmpdir, config)


def test_non_interactive_external_s3(tmpdir):
    """External S3 needs neither --install-ceph nor --install-minio, and no other storage flag is required"""
    app = runNonInteractive(tmpdir, EXTERNAL_S3_ARGV)
    assert app.getParam("aiservice_s3_host") == "s3.example.com"
    assert app.getParam("aiservice_s3_accesskey") == "testAccessKey"
    assert app.getParam("install_ceph") != "true"
    assert app.getParam("minio_root_user") == ""


def test_non_interactive_minio(tmpdir):
    """--install-minio sets the MinIO connection details"""
    app = runNonInteractive(tmpdir, ["--install-minio", "--minio-root-user", "minioUser", "--minio-root-password", "minioPassword"])
    assert app.getParam("minio_root_user") == "minioUser"
    assert app.getParam("aiservice_s3_host") == "minio-service.minio.svc.cluster.local"
    assert app.getParam("install_ceph") != "true"


def test_non_interactive_ceph(tmpdir):
    """--install-ceph sets install_ceph and default buckets, with no MinIO or external S3 settings"""
    app = runNonInteractive(tmpdir, ["--install-ceph", "--s3-tenants-bucket", "km-tenants", "--s3-templates-bucket", "km-templates"])
    assert app.getParam("install_ceph") == "true"
    assert app.getParam("minio_root_user") == ""
    assert app.getParam("aiservice_s3_host") == ""


def test_non_interactive_ceph_rejects_external_s3(tmpdir):
    """--install-ceph can't be combined with the external S3 connection flags"""
    with pytest.raises(SystemExit):
        runNonInteractive(tmpdir, ["--install-ceph"] + EXTERNAL_S3_ARGV)
