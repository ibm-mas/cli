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

import re
from unittest import mock
from unittest.mock import MagicMock
from kubernetes.client.rest import ApiException
from kubernetes.dynamic import DynamicClient
from kubernetes.dynamic.exceptions import NotFoundError
from mas.cli.install.catalogs import supportedCatalogs
from mas.cli.aiservice.install.app import AiServiceInstallApp

# These tests do not cover all possible combinations of install parameters. They are a starting point.
# Future improvements should look at generating all possible permutations of the install parameters
# and passing to a set of parameterized tests to increase scenario coverage.


def test_install_noninteractive(tmpdir):
    """Test non-interactive AI Service install.

    GIVEN a complete set of CLI arguments for AI Service install
    WHEN the install command runs in non-interactive mode
    THEN the install pipeline is launched without prompting for input.
    """
    tmpdir.join("authorized_entitlement.lic").write("testLicense")
    tmpdir.join("aiservice-tenant-affinity-config.yaml").write("#")
    tmpdir.join("aiservice-tenant-operator-config.yaml").write("#")
    with mock.patch("mas.cli.cli.config"):
        dynamic_client = MagicMock(DynamicClient)
        resources = MagicMock()
        dynamic_client.resources = resources
        routes_api = MagicMock()
        catalog_api = MagicMock()
        crd_api = MagicMock()
        namespace_api = MagicMock()
        cluster_role_binding_api = MagicMock()
        pvc_api = MagicMock()
        secret_api = MagicMock()
        resource_apis = {
            "CatalogSource": catalog_api,
            "Route": routes_api,
            "CustomResourceDefinition": crd_api,
            "Namespace": namespace_api,
            "ClusterRoleBinding": cluster_role_binding_api,
            "PersistentVolumeClaim": pvc_api,
            "Secret": secret_api,
        }
        resources.get.side_effect = lambda **kwargs: resource_apis.get(kwargs["kind"], None)
        route = MagicMock()
        route.spec = MagicMock()
        route.spec.host = "maximo.ibm.com"
        route.spec.displayName = supportedCatalogs["amd64"][1]
        routes_api.get.return_value = route
        catalog_api.get.side_effect = NotFoundError(ApiException(status="404"))
        with (
            mock.patch("mas.cli.cli.DynamicClient") as dynamic_client_class,
            mock.patch("mas.cli.cli.getNodes") as get_nodes,
            mock.patch("mas.cli.cli.isAirgapInstall") as is_airgap_install,
            mock.patch("mas.cli.aiservice.install.app.getCurrentCatalog") as get_current_catalog,
            mock.patch("mas.cli.aiservice.install.app.installOpenShiftPipelines"),
            mock.patch("mas.cli.aiservice.install.app.updateTektonDefinitions"),
            mock.patch("mas.cli.aiservice.install.app.prepareAiServicePipelinesNamespace"),
            mock.patch("mas.cli.aiservice.install.app.launchInstallPipeline") as launch_ai_service_install_pipeline,
        ):
            dynamic_client_class.return_value = dynamic_client
            get_nodes.return_value = [{"status": {"nodeInfo": {"architecture": "amd64"}}}]
            is_airgap_install.return_value = False
            get_current_catalog.return_value = {"catalogId": supportedCatalogs["amd64"][1]}
            launch_ai_service_install_pipeline.return_value = "https://pipeline.test.maximo.ibm.com"
            with mock.patch("mas.cli.cli.isSNO") as is_sno:
                is_sno.return_value = False
                app = AiServiceInstallApp()
                app.install(
                    [
                        "--mas-catalog-version",
                        "v9-250828-amd64",
                        "--ibm-entitlement-key",
                        "testEntitlementKey",
                        "--aiservice-instance-id",
                        "testInstanceId",
                        "--storage-class-rwo",
                        "nfs-client",
                        "--storage-class-rwx",
                        "nfs-client",
                        "--storage-pipeline",
                        "nfs-client",
                        "--storage-accessmode",
                        "ReadWriteMany",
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
                        "--aiservice-channel",
                        "9.1.x",
                        "--domain",
                        "aiservice.example.com",
                        "--dns-provider",
                        "cis",
                        "--cis-email",
                        "cis@example.com",
                        "--cis-apikey",
                        "testCisApiKey",
                        "--cis-crn",
                        "crn:v1:test",
                        "--cis-subdomain",
                        "aiservice",
                        "--ocp-ingress",
                        "cluster-ingress.example.com",
                        "--aiservice-certificate-issuer",
                        "testInstanceId-cis-le-prod",
                        "--enable-ipv6",
                        "--install-minio",
                        "--s3-tenants-bucket",
                        "km-tenants",
                        "--s3-templates-bucket",
                        "km-templates",
                        "--watsonxai-apikey",
                        "test",
                        "--watsonxai-url",
                        "https://us-south.ml.cloud.ibm.com",
                        "--watsonxai-project-id",
                        "test",
                        "--watsonxai-ca-crt",
                        "testWxCaCrt",
                        "--watsonxai-deployment-id",
                        "testDeploymentId",
                        "--watsonxai-space-id",
                        "testSpaceId",
                        "--watsonxai-instance-id",
                        "testWxInstanceId",
                        "--watsonxai-username",
                        "testWxUsername",
                        "--watsonxai-version",
                        "testWxVersion",
                        "--watsonxai-onprem",
                        "testWxonprem",
                        "--minio-root-user",
                        "test",
                        "--minio-root-password",
                        "test",
                        "--tenant-entitlement-type",
                        "standard",
                        "--tenant-entitlement-start-date",
                        "2025-08-28",
                        "--tenant-entitlement-end-date",
                        "2026-08-28",
                        "--tenant-scheduling-config-file",
                        f"{tmpdir}/aiservice-tenant-affinity-config.yaml",
                        "--tenant-operator-config-file",
                        f"{tmpdir}/aiservice-tenant-operator-config.yaml",
                        "--rsl-ca-crt",
                        "testRslCaCert",
                        "--accept-license",
                        "--no-confirm",
                        "--skip-pre-check",
                    ]
                )


def test_install_interactive_advanced(tmpdir):
    """Test advanced interactive AI Service install flow.

    GIVEN advanced interactive answers including custom domain and CIS DNS setup
    WHEN the install command runs interactively
    THEN the workflow completes using the updated DNS and certificate prompts.
    """
    tmpdir.join("authorized_entitlement.lic").write("testLicense")
    tmpdir.join("aiservice-tenant-affinity-config.yaml").write("#")
    tmpdir.join("aiservice-tenant-operator-config.yaml").write("#")
    tmpdir.join("mongodb-system.yaml").write("#")
    tmpdir.join("cert.crt").write("#")
    with mock.patch("mas.cli.cli.config"):
        dynamic_client = MagicMock(DynamicClient)
        resources = MagicMock()
        dynamic_client.resources = resources
        routes_api = MagicMock()
        catalog_api = MagicMock()
        crd_api = MagicMock()
        namespace_api = MagicMock()
        cluster_role_binding_api = MagicMock()
        pvc_api = MagicMock()
        secret_api = MagicMock()
        storage_class_api = MagicMock()
        license_api = MagicMock()
        resource_apis = {
            "CatalogSource": catalog_api,
            "Route": routes_api,
            "CustomResourceDefinition": crd_api,
            "Namespace": namespace_api,
            "ClusterRoleBinding": cluster_role_binding_api,
            "PersistentVolumeClaim": pvc_api,
            "Secret": secret_api,
            "StorageClass": storage_class_api,
            "LicenseService": license_api,
        }
        resources.get.side_effect = lambda **kwargs: resource_apis.get(kwargs["kind"], None)
        route = MagicMock()
        route.spec = MagicMock()
        route.spec.host = "maximo.ibm.com"
        route.spec.displayName = supportedCatalogs["amd64"][1]
        routes_api.get.return_value = route
        catalog_api.get.side_effect = NotFoundError(ApiException(status="404"))
        with (
            mock.patch("mas.cli.cli.DynamicClient") as dynamic_client_class,
            mock.patch("mas.cli.cli.getNodes") as get_nodes,
            mock.patch("mas.cli.cli.isAirgapInstall") as is_airgap_install,
            mock.patch("mas.cli.aiservice.install.app.getCurrentCatalog") as get_current_catalog,
            mock.patch("mas.cli.aiservice.install.app.installOpenShiftPipelines"),
            mock.patch("mas.cli.aiservice.install.app.updateTektonDefinitions"),
            mock.patch("mas.cli.aiservice.install.app.prepareAiServicePipelinesNamespace"),
            mock.patch("mas.cli.aiservice.install.app.launchInstallPipeline") as launch_ai_service_install_pipeline,
            mock.patch("mas.cli.cli.isSNO") as is_sno,
            mock.patch("mas.cli.displayMixins.prompt") as mixins_prompt,
            mock.patch("mas.cli.aiservice.install.app.prompt") as app_prompt,
            mock.patch("mas.cli.aiservice.install.app.getStorageClasses") as get_storage_classes,
            mock.patch("mas.cli.displayMixins.PromptSession") as prompt_session_class,
        ):
            dynamic_client_class.return_value = dynamic_client
            get_nodes.return_value = [{"status": {"nodeInfo": {"architecture": "amd64"}}}]
            is_airgap_install.return_value = False
            get_current_catalog.return_value = {"catalogId": supportedCatalogs["amd64"][1]}
            launch_ai_service_install_pipeline.return_value = "https://pipeline.test.maximo.ibm.com"
            is_sno.return_value = False

            def set_mixin_prompt_input(**kwargs):
                message = str(kwargs["message"])
                if re.match(".*Proceed with this cluster?.*", message):
                    return "y"
                if re.match(".*Show advanced installation options?.*", message):
                    return "y"
                if re.match(".*Select release.*", message):
                    return "9.1"
                if re.match(".*Do you accept the license terms?.*", message):
                    return "y"
                if re.match(".*ReadWriteOnce (RWO) storage class.*", message):
                    return "nfs-client"
                if re.match(".*ReadWriteMany (RWX) storage class.*", message):
                    return "nfs-client"
                if re.match(".*SLS Mode.*", message):
                    return "1"
                if re.match(".*>License file<.*", message):
                    return f"{tmpdir}/authorized_entitlement.lic"
                if re.match(".*>Db2 License file<.*", message):
                    return ""
                if re.match(".*Contact e-mail address.*", message):
                    return "maximo@ibm.com"
                if re.match(".*Contact first name.*", message):
                    return "Test"
                if re.match(".*Contact last name.*", message):
                    return "Test"
                if re.match(r".*IBM Data Reporter Operator \(DRO\) Namespace.*", message):
                    return "redhat-marketplace"
                if re.match(".*IBM entitlement key.*", message):
                    return "testEntitlementKey"
                if re.match(".*Instance ID.*", message):
                    return "apmdevops"
                if re.match(".*Entitlement end date.*", message):
                    return "2027-02-16"
                if re.match(".*Configure Scheduling policies for AI Service tenant.*", message):
                    return "y"
                if re.match(".*Scheduling configuration YAML file.*", message):
                    return f"{tmpdir}/aiservice-tenant-affinity-config.yaml"
                if re.match(".*Customize the AI Service tenant operator deployment.*", message):
                    return "y"
                if re.match(".*Tenant operator configuration YAML file.*", message):
                    return f"{tmpdir}/aiservice-tenant-operator-config.yaml"
                if re.match(".*Watsonxai api key.*", message):
                    return "testWxApiKey"
                if re.match(".*Watsonxai machine learning url.*", message):
                    return "https://us-south.ml.cloud.ibm.com"
                if re.match(".*Watsonxai project id.*", message):
                    return "testProjectId"
                if re.match(".*Does the Watsonxai AI use a self-signed certificate.*", message):
                    return "n"
                if re.match(".*Watsonxai Deployment ID.*", message):
                    return ""
                if re.match(".*Watsonxai Space ID.*", message):
                    return ""
                if re.match(".*Configure an additional LLM provider.*", message):
                    return "n"
                if re.match(".*Operational Mode.*", message):
                    return "1"
                if re.match(".*Install Minio.*", message):
                    return "y"
                if re.match(".*minio root username.*", message):
                    return "username"
                if re.match(".*minio root password.*", message):
                    return "password"
                if re.match(".*Cluster ingress certificate secret name.*", message):
                    return ""
                if re.match(".*Configure.*domain.*certificate management.*", message):
                    return "y"
                if re.match(".*Configure custom domain.*", message):
                    return "y"
                if re.match(".*AI Service domain.*", message):
                    return "aiservice.example.com"
                if re.match(".*DNS Provider.*", message):
                    return "1"
                if re.match(".*CIS e-mail.*", message):
                    return "cis@example.com"
                if re.match(".*CIS API token.*", message):
                    return "testCisApiKey"
                if re.match(".*CIS CRN.*", message):
                    return "crn:v1:test"
                if re.match(".*CIS subdomain.*", message):
                    return "aiservice"
                if re.match(".*Certificate issuer.*", message):
                    return "1"
                if re.match(".*Configure enhanced security for CIS.*", message):
                    return "y"
                if re.match(".*CIS service name.*", message):
                    return "test-cis-service"
                if re.match(".*Update existing CIS DNS entries.*", message):
                    return "y"
                if re.match(".*Enable WAF.*", message):
                    return "y"
                if re.match(".*Enable CIS proxy.*", message):
                    return "n"
                if re.match(".*Delete wildcard DNS entries in CIS.*", message):
                    return "n"
                if re.match(".*Override and delete existing edge certificates in CIS instance.*", message):
                    return "y"
                if re.match(".*Cluster Ingress Domain Override.*", message):
                    return ""
                if re.match(".*Enable IPv6 SingleStack networking.*", message):
                    return "y"
                if re.match(".*Does the RSL API use a self-signed certificate.*", message):
                    return "n"
                if re.match(".*Do you want to use an external database.*", message):
                    return "n"
                if re.match(".*Create MongoDb cluster.*", message):
                    return "n"
                if re.match(".*Select Local configuration directory.*", message):
                    return str(tmpdir)
                if re.match(".*MongoDb Username.*", message):
                    return "mongodbUser"
                if re.match(".*MongoDb Password.*", message):
                    return "mongodbPassword"
                if re.match(".*Path to certificate file.*", message):
                    return f"{tmpdir}/cert.crt"
                if re.match(".*System mongodb configuration file 'mongodb-system.yaml' already exists", message):
                    return "n"
                if re.match(".*Proceed with these settings.*", message):
                    return "y"
                if re.match(".*Copy this command to your clipboard.*", message):
                    return "n"
                if re.match(".*Save this command as a script file.*", message):
                    return "n"
                if re.match(".*Wait for PVCs to bind.*", message):
                    return "n"

            mixins_prompt.side_effect = set_mixin_prompt_input
            prompt_session_instance = MagicMock()
            prompt_session_class.return_value = prompt_session_instance
            prompt_session_instance.prompt.side_effect = set_mixin_prompt_input

            def set_app_prompt_input(**kwargs):
                message = str(kwargs["message"])
                if re.match(".*ReadWriteOnce (RWO) storage class.*", message):
                    return "nfs-client"
                if re.match(".*ReadWriteMany (RWX) storage class.*", message):
                    return "nfs-client"

            app_prompt.side_effect = set_app_prompt_input

            storage_class = MagicMock()
            get_storage_classes.return_value = [storage_class]
            storage_class.metadata = MagicMock()
            storage_class.metadata.name = "nfs-client"
            app = AiServiceInstallApp()
            app.install(argv=[])


def test_install_interactive_simplified(tmpdir):
    """Test simplified interactive AI Service install flow.

    GIVEN simplified interactive answers for the default AI Service setup
    WHEN the install command runs interactively
    THEN the workflow completes without the advanced DNS and certificate prompts.
    """
    tmpdir.join("authorized_entitlement.lic").write("testLicense")
    tmpdir.join("mongodb-system.yaml").write("#")
    tmpdir.join("cert.crt").write("#")
    with mock.patch("mas.cli.cli.config"):
        dynamic_client = MagicMock(DynamicClient)
        resources = MagicMock()
        dynamic_client.resources = resources
        routes_api = MagicMock()
        catalog_api = MagicMock()
        crd_api = MagicMock()
        namespace_api = MagicMock()
        cluster_role_binding_api = MagicMock()
        pvc_api = MagicMock()
        secret_api = MagicMock()
        storage_class_api = MagicMock()
        license_api = MagicMock()
        resource_apis = {
            "CatalogSource": catalog_api,
            "Route": routes_api,
            "CustomResourceDefinition": crd_api,
            "Namespace": namespace_api,
            "ClusterRoleBinding": cluster_role_binding_api,
            "PersistentVolumeClaim": pvc_api,
            "Secret": secret_api,
            "StorageClass": storage_class_api,
            "LicenseService": license_api,
        }
        resources.get.side_effect = lambda **kwargs: resource_apis.get(kwargs["kind"], None)
        route = MagicMock()
        route.spec = MagicMock()
        route.spec.host = "maximo.ibm.com"
        route.spec.displayName = supportedCatalogs["amd64"][1]
        routes_api.get.return_value = route
        catalog_api.get.side_effect = NotFoundError(ApiException(status="404"))
        with (
            mock.patch("mas.cli.cli.DynamicClient") as dynamic_client_class,
            mock.patch("mas.cli.cli.getNodes") as get_nodes,
            mock.patch("mas.cli.cli.isAirgapInstall") as is_airgap_install,
            mock.patch("mas.cli.aiservice.install.app.getCurrentCatalog") as get_current_catalog,
            mock.patch("mas.cli.aiservice.install.app.installOpenShiftPipelines"),
            mock.patch("mas.cli.aiservice.install.app.updateTektonDefinitions"),
            mock.patch("mas.cli.aiservice.install.app.prepareAiServicePipelinesNamespace"),
            mock.patch("mas.cli.aiservice.install.app.launchInstallPipeline") as launch_ai_service_install_pipeline,
            mock.patch("mas.cli.cli.isSNO") as is_sno,
            mock.patch("mas.cli.displayMixins.prompt") as mixins_prompt,
            mock.patch("mas.cli.aiservice.install.app.prompt") as app_prompt,
            mock.patch("mas.cli.aiservice.install.app.getStorageClasses") as get_storage_classes,
            mock.patch("mas.cli.displayMixins.PromptSession") as prompt_session_class,
        ):
            dynamic_client_class.return_value = dynamic_client
            get_nodes.return_value = [{"status": {"nodeInfo": {"architecture": "amd64"}}}]
            is_airgap_install.return_value = False
            get_current_catalog.return_value = {"catalogId": supportedCatalogs["amd64"][1]}
            launch_ai_service_install_pipeline.return_value = "https://pipeline.test.maximo.ibm.com"
            is_sno.return_value = False

            def set_mixin_prompt_input(**kwargs):
                message = str(kwargs["message"])
                if re.match(".*Proceed with this cluster?.*", message):
                    return "y"
                if re.match(".*Show advanced installation options?.*", message):
                    return "n"
                if re.match(".*Select release.*", message):
                    return "9.1"
                if re.match(".*Do you accept the license terms?.*", message):
                    return "y"
                if re.match(".*ReadWriteOnce (RWO) storage class.*", message):
                    return "nfs-client"
                if re.match(".*ReadWriteMany (RWX) storage class.*", message):
                    return "nfs-client"
                if re.match(".*SLS Mode.*", message):
                    return "1"
                if re.match(".*>License file<.*", message):
                    return f"{tmpdir}/authorized_entitlement.lic"
                if re.match(".*>Db2 License file<.*", message):
                    return ""
                if re.match(".*Contact e-mail address.*", message):
                    return "maximo@ibm.com"
                if re.match(".*Contact first name.*", message):
                    return "Test"
                if re.match(".*Contact last name.*", message):
                    return "Test"
                if re.match(r".*IBM Data Reporter Operator \(DRO\) Namespace.*", message):
                    return "redhat-marketplace"
                if re.match(".*IBM entitlement key.*", message):
                    return "testEntitlementKey"
                if re.match(".*Instance ID.*", message):
                    return "apmdevops"
                if re.match(".*Operational Mode.*", message):
                    return "1"
                if re.match(".*Install Minio.*", message):
                    return "y"
                if re.match(".*minio root username.*", message):
                    return "username"
                if re.match(".*minio root password.*", message):
                    return "password"
                if re.match(".*Entitlement end date.*", message):
                    return "2027-02-16"
                if re.match(".*Watsonxai api key.*", message):
                    return "testWxApiKey"
                if re.match(".*Watsonxai machine learning url.*", message):
                    return "https://us-south.ml.cloud.ibm.com"
                if re.match(".*Watsonxai project id.*", message):
                    return "testProjectId"
                if re.match(".*Does the Watsonxai AI use a self-signed certificate.*", message):
                    return "n"
                if re.match(".*Watsonxai Deployment ID.*", message):
                    return ""
                if re.match(".*Watsonxai Space ID.*", message):
                    return ""
                if re.match(".*Configure an additional LLM provider.*", message):
                    return "n"
                if re.match(".*Does the RSL API use a self-signed certificate.*", message):
                    return "n"
                if re.match(".*Do you want to use an external database.*", message):
                    return "n"
                if re.match(".*Create MongoDb cluster.*", message):
                    return "n"
                if re.match(".*Select Local configuration directory.*", message):
                    return str(tmpdir)
                if re.match(".*MongoDb Username.*", message):
                    return "mongodbUser"
                if re.match(".*MongoDb Password.*", message):
                    return "mongodbPassword"
                if re.match(".*Path to certificate file.*", message):
                    return f"{tmpdir}/cert.crt"
                if re.match(".*System mongodb configuration file 'mongodb-system.yaml' already exists", message):
                    return "n"
                if re.match(".*Proceed with these settings.*", message):
                    return "y"
                if re.match(".*Copy this command to your clipboard.*", message):
                    return "n"
                if re.match(".*Save this command as a script file.*", message):
                    return "n"
                if re.match(".*Wait for PVCs to bind.*", message):
                    return "n"

            mixins_prompt.side_effect = set_mixin_prompt_input
            prompt_session_instance = MagicMock()
            prompt_session_class.return_value = prompt_session_instance
            prompt_session_instance.prompt.side_effect = set_mixin_prompt_input

            def set_app_prompt_input(**kwargs):
                message = str(kwargs["message"])
                if re.match(".*ReadWriteOnce (RWO) storage class.*", message):
                    return "nfs-client"
                if re.match(".*ReadWriteMany (RWX) storage class.*", message):
                    return "nfs-client"

            app_prompt.side_effect = set_app_prompt_input

            storage_class = MagicMock()
            get_storage_classes.return_value = [storage_class]
            storage_class.metadata = MagicMock()
            storage_class.metadata.name = "nfs-client"
            app = AiServiceInstallApp()
            app.install(argv=[])


def test_install_interactive_llm_provider(tmpdir):
    """Test interactive AI Service install configuring an additional LLM provider.

    GIVEN simplified interactive answers including an additional LLM provider (e.g. Google GEAP)
    WHEN the install command runs interactively
    THEN the LLM provider answers are stored in the pipeline params.
    """
    tmpdir.join("authorized_entitlement.lic").write("testLicense")
    tmpdir.join("mongodb-system.yaml").write("#")
    tmpdir.join("cert.crt").write("#")
    with mock.patch("mas.cli.cli.config"):
        dynamic_client = MagicMock(DynamicClient)
        resources = MagicMock()
        dynamic_client.resources = resources
        routes_api = MagicMock()
        catalog_api = MagicMock()
        crd_api = MagicMock()
        namespace_api = MagicMock()
        cluster_role_binding_api = MagicMock()
        pvc_api = MagicMock()
        secret_api = MagicMock()
        storage_class_api = MagicMock()
        license_api = MagicMock()
        resource_apis = {
            "CatalogSource": catalog_api,
            "Route": routes_api,
            "CustomResourceDefinition": crd_api,
            "Namespace": namespace_api,
            "ClusterRoleBinding": cluster_role_binding_api,
            "PersistentVolumeClaim": pvc_api,
            "Secret": secret_api,
            "StorageClass": storage_class_api,
            "LicenseService": license_api,
        }
        resources.get.side_effect = lambda **kwargs: resource_apis.get(kwargs["kind"], None)
        route = MagicMock()
        route.spec = MagicMock()
        route.spec.host = "maximo.ibm.com"
        route.spec.displayName = supportedCatalogs["amd64"][1]
        routes_api.get.return_value = route
        catalog_api.get.side_effect = NotFoundError(ApiException(status="404"))
        with (
            mock.patch("mas.cli.cli.DynamicClient") as dynamic_client_class,
            mock.patch("mas.cli.cli.getNodes") as get_nodes,
            mock.patch("mas.cli.cli.isAirgapInstall") as is_airgap_install,
            mock.patch("mas.cli.aiservice.install.app.getCurrentCatalog") as get_current_catalog,
            mock.patch("mas.cli.aiservice.install.app.installOpenShiftPipelines"),
            mock.patch("mas.cli.aiservice.install.app.updateTektonDefinitions"),
            mock.patch("mas.cli.aiservice.install.app.prepareAiServicePipelinesNamespace"),
            mock.patch("mas.cli.aiservice.install.app.launchInstallPipeline") as launch_ai_service_install_pipeline,
            mock.patch("mas.cli.cli.isSNO") as is_sno,
            mock.patch("mas.cli.displayMixins.prompt") as mixins_prompt,
            mock.patch("mas.cli.aiservice.install.app.prompt") as app_prompt,
            mock.patch("mas.cli.aiservice.install.app.getStorageClasses") as get_storage_classes,
            mock.patch("mas.cli.displayMixins.PromptSession") as prompt_session_class,
        ):
            dynamic_client_class.return_value = dynamic_client
            get_nodes.return_value = [{"status": {"nodeInfo": {"architecture": "amd64"}}}]
            is_airgap_install.return_value = False
            get_current_catalog.return_value = {"catalogId": supportedCatalogs["amd64"][1]}
            launch_ai_service_install_pipeline.return_value = "https://pipeline.test.maximo.ibm.com"
            is_sno.return_value = False

            def set_mixin_prompt_input(**kwargs):
                message = str(kwargs["message"])
                if re.match(".*Proceed with this cluster?.*", message):
                    return "y"
                if re.match(".*Show advanced installation options?.*", message):
                    return "n"
                if re.match(".*Select release.*", message):
                    return "9.1"
                if re.match(".*Do you accept the license terms?.*", message):
                    return "y"
                if re.match(".*ReadWriteOnce (RWO) storage class.*", message):
                    return "nfs-client"
                if re.match(".*ReadWriteMany (RWX) storage class.*", message):
                    return "nfs-client"
                if re.match(".*SLS Mode.*", message):
                    return "1"
                if re.match(".*>License file<.*", message):
                    return f"{tmpdir}/authorized_entitlement.lic"
                if re.match(".*>Db2 License file<.*", message):
                    return ""
                if re.match(".*Contact e-mail address.*", message):
                    return "maximo@ibm.com"
                if re.match(".*Contact first name.*", message):
                    return "Test"
                if re.match(".*Contact last name.*", message):
                    return "Test"
                if re.match(r".*IBM Data Reporter Operator \(DRO\) Namespace.*", message):
                    return "redhat-marketplace"
                if re.match(".*IBM entitlement key.*", message):
                    return "testEntitlementKey"
                if re.match(".*Instance ID.*", message):
                    return "apmdevops"
                if re.match(".*Operational Mode.*", message):
                    return "1"
                if re.match(".*Install Minio.*", message):
                    return "y"
                if re.match(".*minio root username.*", message):
                    return "username"
                if re.match(".*minio root password.*", message):
                    return "password"
                if re.match(".*Entitlement end date.*", message):
                    return "2027-02-16"
                if re.match(".*Watsonxai api key.*", message):
                    return "testWxApiKey"
                if re.match(".*Watsonxai machine learning url.*", message):
                    return "https://us-south.ml.cloud.ibm.com"
                if re.match(".*Watsonxai project id.*", message):
                    return "testProjectId"
                if re.match(".*Does the Watsonxai AI use a self-signed certificate.*", message):
                    return "n"
                if re.match(".*Watsonxai Deployment ID.*", message):
                    return ""
                if re.match(".*Watsonxai Space ID.*", message):
                    return ""
                if re.match(".*Configure an additional LLM provider.*", message):
                    return "y"
                if re.match(".*LLM provider, e.g. geap.*", message):
                    return "geap"
                if re.match(".*LLM API format.*", message):
                    return "openai"
                if re.match(".*LLM model ID.*", message):
                    return "openai/gpt-oss-120b-maas"
                if re.match(".*LLM OAuth client ID.*", message):
                    return "testLlmClientId"
                if re.match(".*LLM OAuth client secret.*", message):
                    return "testLlmClientSecret"
                if re.match(".*LLM OAuth refresh token.*", message):
                    return "testLlmRefreshToken"
                if re.match(".*Does the RSL API use a self-signed certificate.*", message):
                    return "n"
                if re.match(".*Do you want to use an external database.*", message):
                    return "n"
                if re.match(".*Create MongoDb cluster.*", message):
                    return "n"
                if re.match(".*Select Local configuration directory.*", message):
                    return str(tmpdir)
                if re.match(".*MongoDb Username.*", message):
                    return "mongodbUser"
                if re.match(".*MongoDb Password.*", message):
                    return "mongodbPassword"
                if re.match(".*Path to certificate file.*", message):
                    return f"{tmpdir}/cert.crt"
                if re.match(".*System mongodb configuration file 'mongodb-system.yaml' already exists", message):
                    return "n"
                if re.match(".*Proceed with these settings.*", message):
                    return "y"
                if re.match(".*Copy this command to your clipboard.*", message):
                    return "n"
                if re.match(".*Save this command as a script file.*", message):
                    return "n"
                if re.match(".*Wait for PVCs to bind.*", message):
                    return "n"

            mixins_prompt.side_effect = set_mixin_prompt_input
            prompt_session_instance = MagicMock()
            prompt_session_class.return_value = prompt_session_instance
            prompt_session_instance.prompt.side_effect = set_mixin_prompt_input

            def set_app_prompt_input(**kwargs):
                message = str(kwargs["message"])
                if re.match(".*ReadWriteOnce (RWO) storage class.*", message):
                    return "nfs-client"
                if re.match(".*ReadWriteMany (RWX) storage class.*", message):
                    return "nfs-client"

            app_prompt.side_effect = set_app_prompt_input

            storage_class = MagicMock()
            get_storage_classes.return_value = [storage_class]
            storage_class.metadata = MagicMock()
            storage_class.metadata.name = "nfs-client"
            app = AiServiceInstallApp()
            app.install(argv=[])

            assert app.getParam("aiservice_llm_provider") == "geap"
            assert app.getParam("aiservice_llm_api_format") == "openai"
            assert app.getParam("aiservice_llm_model_id") == "openai/gpt-oss-120b-maas"
            assert app.getParam("aiservice_llm_client_id") == "testLlmClientId"
            assert app.getParam("aiservice_llm_client_secret") == "testLlmClientSecret"
            assert app.getParam("aiservice_llm_refresh_token") == "testLlmRefreshToken"


def test_install_noninteractive_route53(tmpdir):
    """Test non-interactive AI Service install with Route53 DNS integration.

    GIVEN a complete set of CLI arguments including AWS Route53 DNS provider and AWS credentials
    WHEN the install command runs in non-interactive mode
    THEN the install pipeline is launched with aws_access_key_id and aws_secret_access_key set.
    """
    tmpdir.join("authorized_entitlement.lic").write("testLicense")
    with mock.patch("mas.cli.cli.config"):
        dynamic_client = MagicMock(DynamicClient)
        resources = MagicMock()
        dynamic_client.resources = resources
        routes_api = MagicMock()
        catalog_api = MagicMock()
        crd_api = MagicMock()
        namespace_api = MagicMock()
        cluster_role_binding_api = MagicMock()
        pvc_api = MagicMock()
        secret_api = MagicMock()
        resource_apis = {
            "CatalogSource": catalog_api,
            "Route": routes_api,
            "CustomResourceDefinition": crd_api,
            "Namespace": namespace_api,
            "ClusterRoleBinding": cluster_role_binding_api,
            "PersistentVolumeClaim": pvc_api,
            "Secret": secret_api,
        }
        resources.get.side_effect = lambda **kwargs: resource_apis.get(kwargs["kind"], None)
        route = MagicMock()
        route.spec = MagicMock()
        route.spec.host = "maximo.ibm.com"
        route.spec.displayName = supportedCatalogs["amd64"][1]
        routes_api.get.return_value = route
        catalog_api.get.side_effect = NotFoundError(ApiException(status="404"))
        with (
            mock.patch("mas.cli.cli.DynamicClient") as dynamic_client_class,
            mock.patch("mas.cli.cli.getNodes") as get_nodes,
            mock.patch("mas.cli.cli.isAirgapInstall") as is_airgap_install,
            mock.patch("mas.cli.aiservice.install.app.getCurrentCatalog") as get_current_catalog,
            mock.patch("mas.cli.aiservice.install.app.installOpenShiftPipelines"),
            mock.patch("mas.cli.aiservice.install.app.updateTektonDefinitions"),
            mock.patch("mas.cli.aiservice.install.app.prepareAiServicePipelinesNamespace"),
            mock.patch("mas.cli.aiservice.install.app.launchInstallPipeline") as launch_ai_service_install_pipeline,
        ):
            dynamic_client_class.return_value = dynamic_client
            get_nodes.return_value = [{"status": {"nodeInfo": {"architecture": "amd64"}}}]
            is_airgap_install.return_value = False
            get_current_catalog.return_value = {"catalogId": supportedCatalogs["amd64"][1]}
            launch_ai_service_install_pipeline.return_value = "https://pipeline.test.maximo.ibm.com"
            with mock.patch("mas.cli.cli.isSNO") as is_sno:
                is_sno.return_value = False
                app = AiServiceInstallApp()
                app.install(
                    [
                        "--mas-catalog-version",
                        "v9-250828-amd64",
                        "--ibm-entitlement-key",
                        "testEntitlementKey",
                        "--aiservice-instance-id",
                        "testInstanceId",
                        "--storage-class-rwo",
                        "nfs-client",
                        "--storage-class-rwx",
                        "nfs-client",
                        "--storage-pipeline",
                        "nfs-client",
                        "--storage-accessmode",
                        "ReadWriteMany",
                        "--license-file",
                        f"{tmpdir}/authorized_entitlement.lic",
                        "--contact-email",
                        "maximo@ibm.com",
                        "--contact-firstname",
                        "Test",
                        "--contact-lastname",
                        "Test",
                        "--aiservice-channel",
                        "9.1.x",
                        "--domain",
                        "aiservice.example.com",
                        "--aiservice-certificate-issuer",
                        "testInstanceId-route53-le-prod",
                        "--dns-provider",
                        "route53",
                        "--aws-access-key-id",
                        "testAwsAccessKeyId",
                        "--aws-secret-access-key",
                        "testAwsSecretAccessKey",
                        "--route53-hosted-zone-name",
                        "example.com",
                        "--route53-hosted-zone-region",
                        "us-east-1",
                        "--route53-subdomain",
                        "aiservice",
                        "--route53-email",
                        "route53@example.com",
                        "--install-minio",
                        "--minio-root-user",
                        "test",
                        "--minio-root-password",
                        "test",
                        "--watsonxai-apikey",
                        "test",
                        "--watsonxai-url",
                        "https://us-south.ml.cloud.ibm.com",
                        "--watsonxai-project-id",
                        "test",
                        "--tenant-entitlement-type",
                        "standard",
                        "--tenant-entitlement-start-date",
                        "2025-08-28",
                        "--tenant-entitlement-end-date",
                        "2026-08-28",
                        "--accept-license",
                        "--no-confirm",
                        "--skip-pre-check",
                    ]
                )

                assert app.getParam("aws_access_key_id") == "testAwsAccessKeyId"
                assert app.getParam("aws_secret_access_key") == "testAwsSecretAccessKey"
                assert app.getParam("dns_provider") == "route53"
                assert app.getParam("route53_hosted_zone_name") == "example.com"
                assert app.getParam("route53_hosted_zone_region") == "us-east-1"
                assert app.getParam("route53_subdomain") == "aiservice"
                assert app.getParam("route53_email") == "route53@example.com"


def test_install_noninteractive_cis_enhanced_security(tmpdir):
    """Test non-interactive AI Service install with CIS enhanced security options.

    GIVEN a complete set of CLI arguments including CIS enhanced security flags
    WHEN the install command runs in non-interactive mode
    THEN the install pipeline is launched with WAF, proxy, wildcard and edge cert settings applied.
    """
    tmpdir.join("authorized_entitlement.lic").write("testLicense")
    with mock.patch("mas.cli.cli.config"):
        dynamic_client = MagicMock(DynamicClient)
        resources = MagicMock()
        dynamic_client.resources = resources
        routes_api = MagicMock()
        catalog_api = MagicMock()
        crd_api = MagicMock()
        namespace_api = MagicMock()
        cluster_role_binding_api = MagicMock()
        pvc_api = MagicMock()
        secret_api = MagicMock()
        resource_apis = {
            "CatalogSource": catalog_api,
            "Route": routes_api,
            "CustomResourceDefinition": crd_api,
            "Namespace": namespace_api,
            "ClusterRoleBinding": cluster_role_binding_api,
            "PersistentVolumeClaim": pvc_api,
            "Secret": secret_api,
        }
        resources.get.side_effect = lambda **kwargs: resource_apis.get(kwargs["kind"], None)
        route = MagicMock()
        route.spec = MagicMock()
        route.spec.host = "maximo.ibm.com"
        route.spec.displayName = supportedCatalogs["amd64"][1]
        routes_api.get.return_value = route
        catalog_api.get.side_effect = NotFoundError(ApiException(status="404"))
        with (
            mock.patch("mas.cli.cli.DynamicClient") as dynamic_client_class,
            mock.patch("mas.cli.cli.getNodes") as get_nodes,
            mock.patch("mas.cli.cli.isAirgapInstall") as is_airgap_install,
            mock.patch("mas.cli.aiservice.install.app.getCurrentCatalog") as get_current_catalog,
            mock.patch("mas.cli.aiservice.install.app.installOpenShiftPipelines"),
            mock.patch("mas.cli.aiservice.install.app.updateTektonDefinitions"),
            mock.patch("mas.cli.aiservice.install.app.prepareAiServicePipelinesNamespace"),
            mock.patch("mas.cli.aiservice.install.app.launchInstallPipeline") as launch_ai_service_install_pipeline,
        ):
            dynamic_client_class.return_value = dynamic_client
            get_nodes.return_value = [{"status": {"nodeInfo": {"architecture": "amd64"}}}]
            is_airgap_install.return_value = False
            get_current_catalog.return_value = {"catalogId": supportedCatalogs["amd64"][1]}
            launch_ai_service_install_pipeline.return_value = "https://pipeline.test.maximo.ibm.com"
            with mock.patch("mas.cli.cli.isSNO") as is_sno:
                is_sno.return_value = False
                app = AiServiceInstallApp()
                app.install(
                    [
                        "--mas-catalog-version",
                        "v9-250828-amd64",
                        "--ibm-entitlement-key",
                        "testEntitlementKey",
                        "--aiservice-instance-id",
                        "testInstanceId",
                        "--storage-class-rwo",
                        "nfs-client",
                        "--storage-class-rwx",
                        "nfs-client",
                        "--storage-pipeline",
                        "nfs-client",
                        "--storage-accessmode",
                        "ReadWriteMany",
                        "--license-file",
                        f"{tmpdir}/authorized_entitlement.lic",
                        "--contact-email",
                        "maximo@ibm.com",
                        "--contact-firstname",
                        "Test",
                        "--contact-lastname",
                        "Test",
                        "--aiservice-channel",
                        "9.1.x",
                        "--domain",
                        "aiservice.example.com",
                        "--dns-provider",
                        "cis",
                        "--cis-email",
                        "cis@example.com",
                        "--cis-apikey",
                        "testCisApiKey",
                        "--cis-crn",
                        "crn:v1:test",
                        "--cis-subdomain",
                        "aiservice",
                        "--cis-service-name",
                        "test-cis-service",
                        "--cis-enhanced-security",
                        "--update-dns-entries",
                        "--cis-waf",
                        "--delete-wildcards",
                        "--override-edge-certs",
                        "--aiservice-certificate-issuer",
                        "testInstanceId-cis-le-prod",
                        "--install-minio",
                        "--minio-root-user",
                        "test",
                        "--minio-root-password",
                        "test",
                        "--watsonxai-apikey",
                        "test",
                        "--watsonxai-url",
                        "https://us-south.ml.cloud.ibm.com",
                        "--watsonxai-project-id",
                        "test",
                        "--tenant-entitlement-type",
                        "standard",
                        "--tenant-entitlement-start-date",
                        "2025-08-28",
                        "--tenant-entitlement-end-date",
                        "2026-08-28",
                        "--accept-license",
                        "--no-confirm",
                        "--skip-pre-check",
                    ]
                )

                # Verify the new CIS params are correctly set in the pipeline params
                assert app.getParam("cis_enhanced_security") == "true"
                assert app.getParam("update_dns_entries") == "true"
                assert app.getParam("cis_waf") == "true"
                assert app.getParam("delete_wildcards") == "true"
                assert app.getParam("override_edge_certs") == "true"
                assert app.getParam("cis_service_name") == "test-cis-service"
                assert app.getParam("cis_entries_to_add") == "aiservice"


def test_install_noninteractive_llm_provider(tmpdir):
    """Test non-interactive AI Service install with LLM provider (e.g. Google GEAP) options.

    GIVEN a complete set of CLI arguments including the --llm-* flags
    WHEN the install command runs in non-interactive mode
    THEN the LLM provider values are passed through to the pipeline params.
    """
    tmpdir.join("authorized_entitlement.lic").write("testLicense")
    with mock.patch("mas.cli.cli.config"):
        dynamic_client = MagicMock(DynamicClient)
        resources = MagicMock()
        dynamic_client.resources = resources
        routes_api = MagicMock()
        catalog_api = MagicMock()
        crd_api = MagicMock()
        namespace_api = MagicMock()
        cluster_role_binding_api = MagicMock()
        pvc_api = MagicMock()
        secret_api = MagicMock()
        resource_apis = {
            "CatalogSource": catalog_api,
            "Route": routes_api,
            "CustomResourceDefinition": crd_api,
            "Namespace": namespace_api,
            "ClusterRoleBinding": cluster_role_binding_api,
            "PersistentVolumeClaim": pvc_api,
            "Secret": secret_api,
        }
        resources.get.side_effect = lambda **kwargs: resource_apis.get(kwargs["kind"], None)
        route = MagicMock()
        route.spec = MagicMock()
        route.spec.host = "maximo.ibm.com"
        route.spec.displayName = supportedCatalogs["amd64"][1]
        routes_api.get.return_value = route
        catalog_api.get.side_effect = NotFoundError(ApiException(status="404"))
        with (
            mock.patch("mas.cli.cli.DynamicClient") as dynamic_client_class,
            mock.patch("mas.cli.cli.getNodes") as get_nodes,
            mock.patch("mas.cli.cli.isAirgapInstall") as is_airgap_install,
            mock.patch("mas.cli.aiservice.install.app.getCurrentCatalog") as get_current_catalog,
            mock.patch("mas.cli.aiservice.install.app.installOpenShiftPipelines"),
            mock.patch("mas.cli.aiservice.install.app.updateTektonDefinitions"),
            mock.patch("mas.cli.aiservice.install.app.prepareAiServicePipelinesNamespace"),
            mock.patch("mas.cli.aiservice.install.app.launchInstallPipeline") as launch_ai_service_install_pipeline,
        ):
            dynamic_client_class.return_value = dynamic_client
            get_nodes.return_value = [{"status": {"nodeInfo": {"architecture": "amd64"}}}]
            is_airgap_install.return_value = False
            get_current_catalog.return_value = {"catalogId": supportedCatalogs["amd64"][1]}
            launch_ai_service_install_pipeline.return_value = "https://pipeline.test.maximo.ibm.com"
            with mock.patch("mas.cli.cli.isSNO") as is_sno:
                is_sno.return_value = False
                app = AiServiceInstallApp()
                app.install(
                    [
                        "--mas-catalog-version",
                        "v9-250828-amd64",
                        "--ibm-entitlement-key",
                        "testEntitlementKey",
                        "--aiservice-instance-id",
                        "testInstanceId",
                        "--storage-class-rwo",
                        "nfs-client",
                        "--storage-class-rwx",
                        "nfs-client",
                        "--storage-pipeline",
                        "nfs-client",
                        "--storage-accessmode",
                        "ReadWriteMany",
                        "--license-file",
                        f"{tmpdir}/authorized_entitlement.lic",
                        "--contact-email",
                        "maximo@ibm.com",
                        "--contact-firstname",
                        "Test",
                        "--contact-lastname",
                        "Test",
                        "--aiservice-channel",
                        "9.1.x",
                        "--domain",
                        "aiservice.example.com",
                        "--dns-provider",
                        "cis",
                        "--cis-email",
                        "cis@example.com",
                        "--cis-apikey",
                        "testCisApiKey",
                        "--cis-crn",
                        "crn:v1:test",
                        "--cis-subdomain",
                        "aiservice",
                        "--aiservice-certificate-issuer",
                        "testInstanceId-cis-le-prod",
                        "--install-minio",
                        "--minio-root-user",
                        "test",
                        "--minio-root-password",
                        "test",
                        "--watsonxai-apikey",
                        "test",
                        "--watsonxai-url",
                        "https://us-south.ml.cloud.ibm.com",
                        "--watsonxai-project-id",
                        "test",
                        "--llm-provider",
                        "geap",
                        "--llm-api-format",
                        "openai",
                        "--llm-model-id",
                        "openai/gpt-oss-120b-maas",
                        "--llm-client-id",
                        "testLlmClientId",
                        "--llm-client-secret",
                        "testLlmClientSecret",
                        "--llm-refresh-token",
                        "testLlmRefreshToken",
                        "--tenant-entitlement-type",
                        "standard",
                        "--tenant-entitlement-start-date",
                        "2025-08-28",
                        "--tenant-entitlement-end-date",
                        "2026-08-28",
                        "--accept-license",
                        "--no-confirm",
                        "--skip-pre-check",
                    ]
                )

                assert app.getParam("aiservice_llm_provider") == "geap"
                assert app.getParam("aiservice_llm_api_format") == "openai"
                assert app.getParam("aiservice_llm_model_id") == "openai/gpt-oss-120b-maas"
                assert app.getParam("aiservice_llm_client_id") == "testLlmClientId"
                assert app.getParam("aiservice_llm_client_secret") == "testLlmClientSecret"
                assert app.getParam("aiservice_llm_refresh_token") == "testLlmRefreshToken"
                # The same params must reach the pipeline launch
                launched_params = launch_ai_service_install_pipeline.call_args.kwargs["params"]
                assert launched_params["aiservice_llm_client_id"] == "testLlmClientId"
