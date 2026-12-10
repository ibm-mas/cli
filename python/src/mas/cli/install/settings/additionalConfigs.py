# *****************************************************************************
# Copyright (c) 2024, 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

from typing import TYPE_CHECKING, Dict, List, Any, NoReturn
from os import path
from base64 import b64encode
from glob import glob
from prompt_toolkit import print_formatted_text
from mas.devops.utils import isVersionEqualOrAfter

import logging

logger = logging.getLogger(__name__)

# McpiCfg resource applied by the suite-config task (Jinja2 variables are resolved by kubernetes.core.k8s template)
MCPI_CONFIG_FILENAME = "mcpi-system.yaml"
MCPI_CONFIG_TEMPLATE = """---
apiVersion: config.mas.ibm.com/v1
kind: McpiCfg
metadata:
  name: "{{ mas_instance_id }}-mcpi-system"
  namespace: "mas-{{ mas_instance_id }}-core"
  labels:
    mas.ibm.com/configScope: system
    mas.ibm.com/instanceId: "{{ mas_instance_id }}"
spec:
  displayName: "Maximo Cluster Performance Insights"
  config:
    enabled: true
"""

if TYPE_CHECKING:
    from prompt_toolkit.completion import WordCompleter
    from prompt_toolkit.validation import Validator


class AdditionalConfigsMixin:
    if TYPE_CHECKING:
        # Attributes from BaseApp and other mixins
        params: Dict[str, str]
        installMcpi: bool
        _interactiveMode: bool
        localConfigDir: str | None
        noConfirm: bool
        templatesDir: str
        slsLicenseFileLocal: str | None
        db2LicenseFileLocal: str | None
        manualCertsDir: str | None
        showAdvancedOptions: bool
        aiserviceTenantSchedulingConfigFileLocal: str | None
        aiserviceTenantOperatorConfigFileLocal: str | None
        additionalConfigsSecret: Dict[str, Any] | None
        podTemplatesSecret: Dict[str, Any] | None
        slsLicenseFileSecret: Dict[str, Any] | None
        db2LicenseFileSecret: Dict[str, Any] | None
        certsSecret: Dict[str, Any] | None
        aiserviceConfigSecret: Dict[str, Any] | None

        # Methods from BaseApp
        def setParam(self, param: str, value: str) -> None: ...

        def getParam(self, param: str) -> str: ...

        def fatalError(self, message: str, exception: Exception | None = None) -> NoReturn: ...

        # Methods from PrintMixin
        def printH1(self, message: str) -> None: ...

        def printH2(self, message: str) -> None: ...

        def printDescription(self, content: List[str]) -> None: ...

        # Methods from PromptMixin
        def yesOrNo(self, message: str, param: str | None = None) -> bool: ...

        def promptForString(
            self,
            message: str,
            param: str | None = None,
            default: str = "",
            isPassword: bool = False,
            validator: Validator | None = None,
            completer: WordCompleter | None = None,
        ) -> str: ...

        def promptForInt(self, message: str, param: str | None = None, default: int | None = None, min: int | None = None, max: int | None = None) -> int: ...

        def promptForDir(self, message: str, mustExist: bool = True, default: str = "") -> str: ...

        # Methods from other mixins
        def selectLocalConfigDir(self) -> None: ...

    def additionalConfigs(self) -> None:
        if self.isInteractiveMode:
            self.printH1("Additional Configuration")
            self.printDescription(
                [
                    "Additional resource definitions can be applied to the OpenShift Cluster during the MAS configuration step",
                    "The primary purpose of this is to apply configuration for Maximo Application Suite itself, but you can use this to deploy ANY additional resource into your cluster",
                ]
            )

            # If the user already set up BYO MongoDb or Kafka then they have already chosen to use additional configs
            if self.localConfigDir is None:
                if self.yesOrNo("Use additional configurations"):
                    self.selectLocalConfigDir()

        # If we've set up a local config directory then provide details about what's included in it
        # and generate the secret that will be used in the pipeline
        if self.localConfigDir is not None:
            # Get list of files in localConfigDir (both .yaml and .yml are accepted)
            configFiles = glob(f"{self.localConfigDir}/*.yaml") + glob(f"{self.localConfigDir}/*.yml")
            if len(configFiles) == 0:
                self.fatalError(f"No configuration files (*.yaml, *.yml) were found in {self.localConfigDir}")

            print_formatted_text("The following additional configurations will be applied:")
            for cf in configFiles:
                print_formatted_text(f" - {path.basename(cf)}")

            if not self.noConfirm:
                if not self.yesOrNo("Are these the correct configuration files to apply"):
                    print_formatted_text("Additional configuration files were not confirmed.  Aborting installation")
                    exit(0)

            # Generate the secret and apply it to the cluster
            secret = {"apiVersion": "v1", "kind": "Secret", "type": "Opaque", "metadata": {"name": "pipeline-additional-configs"}}
            additionalConfigsSecret = self.addFilesToSecret(secret, self.localConfigDir, "yaml")
            additionalConfigsSecret = self.addFilesToSecret(additionalConfigsSecret, self.localConfigDir, "yml")
            logger.debug(additionalConfigsSecret)
            self.additionalConfigsSecret = additionalConfigsSecret

        # MCPI is enabled by an McpiCfg resource applied by the suite-config task, so inject it into the secret
        if self.installMcpi:
            if self.additionalConfigsSecret is None:
                self.additionalConfigsSecret = {"apiVersion": "v1", "kind": "Secret", "type": "Opaque", "metadata": {"name": "pipeline-additional-configs"}}
            secretData = self.additionalConfigsSecret.setdefault("data", {})
            # A user supplied file with the same name takes precedence
            if MCPI_CONFIG_FILENAME not in secretData:
                secretData[MCPI_CONFIG_FILENAME] = b64encode(MCPI_CONFIG_TEMPLATE.encode("ascii")).decode("ascii")
                print_formatted_text(f"Maximo Cluster Performance Insights (MCPI) configuration will be applied: {MCPI_CONFIG_FILENAME}")

    def podTemplates(self) -> None:
        if self.isInteractiveMode and self.showAdvancedOptions:
            self.printH1("Configure Pod Templates")
            self.printDescription(
                [
                    "The CLI supports two pod template profiles out of the box that allow you to reconfigure MAS for either a guaranteed or best effort QoS level",
                    "For more information about the Kubernetes quality of service (QoS) levels, see <Orange><u>https://kubernetes.io/docs/concepts/workloads/pods/pod-qos/</u></Orange>",
                    "You may also choose to use your own customized pod template definitions",
                ]
            )

            if not self.yesOrNo("Use pod templates"):
                return

            self.printDescription(["Make a selection from the list below:", "", "1. Guaranteed QoS", "2. Best Effort QoS", "3. Custom"])

            podTemplateChoice = self.promptForInt("Select pod templates profile")

            if podTemplateChoice == 1:
                self.podTemplatesKeyword = "guaranteed"
                self.setParam("mas_pod_templates_dir", path.join(self.templatesDir, "pod-templates", "guaranteed"))
            elif podTemplateChoice == 2:
                self.podTemplatesKeyword = "best-effort"
                self.setParam("mas_pod_templates_dir", path.join(self.templatesDir, "pod-templates", "best-effort"))
            elif podTemplateChoice == 3:
                self.podTemplatesKeyword = None
                self.setParam("mas_pod_templates_dir", self.promptForDir("Pod templates directory", mustExist=True))
            else:
                self.fatalError(f"Invalid selection: {podTemplateChoice}")

        if self.getParam("mas_pod_templates_dir") != "":
            templateFilesPath = rf'{self.getParam("mas_pod_templates_dir")}/*.yml'
            templateFiles = glob(templateFilesPath)
            if len(templateFiles) == 0:
                self.fatalError(f"No pod templates (*.yml) were found in {self.getParam('mas_pod_templates_dir')}")

            print_formatted_text("The following pod templates will be applied:")
            for tf in templateFiles:
                print_formatted_text(f" - {path.basename(tf)}")

            if not self.noConfirm:
                if not self.yesOrNo("Are these the correct pod templates to apply"):
                    print_formatted_text("Pod templates were not confirmed.  Aborting installation")
                    exit(0)

            # Generate the secret and apply it to the cluster
            secret = {"apiVersion": "v1", "kind": "Secret", "type": "Opaque", "metadata": {"name": "pipeline-pod-templates"}}
            podTemplatesSecret = self.addFilesToSecret(secret, self.getParam("mas_pod_templates_dir"), "yml")
            logger.debug(podTemplatesSecret)
            self.podTemplatesSecret = podTemplatesSecret

    def manualCertificates(self) -> None:

        if self.getParam("mas_manual_cert_mgmt").lower() == "true":
            certsSecret = {"apiVersion": "v1", "kind": "Secret", "type": "Opaque", "metadata": {"name": "pipeline-certificates"}}

            extensions = ["key", "crt"]

            apps = {
                "mas_app_channel_assist": {"dir": self.manualCertsDir + "/assist/", "keyPrefix": "assist."},
                "mas_app_channel_manage": {"dir": self.manualCertsDir + "/manage/", "keyPrefix": "manage."},
                "mas_app_channel_iot": {"dir": self.manualCertsDir + "/iot/", "keyPrefix": "iot."},
                "mas_app_channel_monitor": {"dir": self.manualCertsDir + "/monitor/", "keyPrefix": "monitor."},
                "mas_app_channel_predict": {"dir": self.manualCertsDir + "/predict/", "keyPrefix": "predict."},
                "mas_app_channel_visualinspection": {"dir": self.manualCertsDir + "/visualinspection/", "keyPrefix": "visualinspection."},
                "mas_app_channel_optimizer": {"dir": self.manualCertsDir + "/optimizer/", "keyPrefix": "optimizer."},
                "mas_app_channel_facilities": {"dir": self.manualCertsDir + "/facilities/", "keyPrefix": "facilities."},
            }

            for file in ["ca.crt", "tls.crt", "tls.key"]:
                if file not in map(path.basename, glob(f"{self.manualCertsDir}/core/*")):
                    self.fatalError(f"{file} is not present in {self.manualCertsDir}/core/")
            for ext in extensions:
                certsSecret = self.addFilesToSecret(certsSecret, self.manualCertsDir + "/core/", ext, "core.")

            for app in apps:
                if self.getParam(app) != "":
                    for file in ["ca.crt", "tls.crt", "tls.key"]:
                        if file not in map(path.basename, glob(f'{apps[app]["dir"]}/*')):
                            self.fatalError(f'{file} is not present in {apps[app]["dir"]}')
                    for ext in extensions:
                        certsSecret = self.addFilesToSecret(certsSecret, apps[app]["dir"], ext, apps[app]["keyPrefix"])

            self.certsSecret = certsSecret

    def slsLicenseFile(self) -> None:
        if self.slsLicenseFileLocal:
            slsLicenseFileSecret = {"apiVersion": "v1", "kind": "Secret", "type": "Opaque", "metadata": {"name": "pipeline-sls-entitlement"}}
            self.setParam("sls_entitlement_file", f"/workspace/entitlement/{path.basename(self.slsLicenseFileLocal)}")
            self.slsLicenseFileSecret = self.addFilesToSecret(slsLicenseFileSecret, self.slsLicenseFileLocal, "")

    def aiserviceConfig(self) -> None:
        self.aiserviceConfigSecret = None
        aiserviceConfigSecret: dict[str, Any] = {"apiVersion": "v1", "kind": "Secret", "type": "Opaque", "metadata": {"name": "pipeline-aiservice-config"}}

        if self.aiserviceTenantSchedulingConfigFileLocal:
            self.setParam("tenant_scheduling_config_file", f"/workspace/aiservice/{path.basename(self.aiserviceTenantSchedulingConfigFileLocal)}")
            self.aiserviceConfigSecret = self.addFilesToSecret(aiserviceConfigSecret, self.aiserviceTenantSchedulingConfigFileLocal, "yaml")

        if self.aiserviceTenantOperatorConfigFileLocal:
            self.setParam("tenant_operator_config_file", f"/workspace/aiservice/{path.basename(self.aiserviceTenantOperatorConfigFileLocal)}")
            self.aiserviceConfigSecret = self.addFilesToSecret(aiserviceConfigSecret, self.aiserviceTenantOperatorConfigFileLocal, "yaml")

    def db2LicenseFile(self) -> None:
        if self.db2LicenseFileLocal:
            db2LicenseFileSecret = {"apiVersion": "v1", "kind": "Secret", "type": "Opaque", "metadata": {"name": "pipeline-db2-license"}}
            self.setParam("db2_license_file", f"/workspace/db2/{path.basename(self.db2LicenseFileLocal)}")
            self.db2LicenseFileSecret = self.addFilesToSecret(db2LicenseFileSecret, self.db2LicenseFileLocal, "")
        else:
            self.db2LicenseFileSecret = None

    def facilitiesPropertiesFile(self) -> None:
        """Handle Facilities properties file upload (MAS 9.2+ only)"""
        self.facilitiesPropertiesSecret = None

        # Check MAS version - Custom FACILITIES.properties is only supported in MAS 9.2+
        mas_facilities_channel = self.getParam("mas_app_channel_facilities")

        # Only process custom file if MAS 9.2+ and file is provided
        self.facilitiesPropertiesFileLocal = self.getParam("mas_ws_facilities_properties_file_local")

        if (
            mas_facilities_channel
            and isVersionEqualOrAfter("9.2.0", mas_facilities_channel)
            and self.facilitiesPropertiesFileLocal
            and self.facilitiesPropertiesFileLocal != ""
        ):
            # Get custom secret name or use default
            secretName = self.getParam("mas_ws_facilities_properties_secret_name")
            if not secretName or secretName == "":
                secretName = "custom-facilities-properties"

            facilitiesPropertiesSecret = {"apiVersion": "v1", "kind": "Secret", "type": "Opaque", "metadata": {"name": "pipeline-facilities-properties"}}

            # Read the file from user's local path
            self.facilitiesPropertiesSecret = self.addFilesToSecret(facilitiesPropertiesSecret, self.facilitiesPropertiesFileLocal, "")

            # Now update the parameters - set workspace path for pipeline use
            self.setParam("mas_ws_facilities_custom_properties", "true")
            self.setParam("mas_ws_facilities_properties_file_local", "/workspace/facilities/FACILITIES.properties")
            self.setParam("mas_ws_facilities_properties_secret_name", secretName)
        else:
            # For MAS 9.1 or earlier, or when no file is provided, use default behavior
            self.setParam("mas_ws_facilities_custom_properties", "false")
            self.setParam("mas_ws_facilities_properties_file_local", "")
            self.setParam("mas_ws_facilities_properties_secret_name", "")

    def addFilesToSecret(self, secretDict: dict, configPath: str, extension: str, keyPrefix: str = "") -> dict:
        """
        Add file (or files) to pipeline-additional-configs
        """
        filesToProcess = []
        if path.isdir(configPath):
            logger.debug(f"Adding all config files in directory {configPath}")
            filesToProcess = glob(f"{configPath}/*.{extension}")
        else:
            logger.debug(f"Adding config file {configPath}")
            filesToProcess = [configPath]

        for fileToProcess in filesToProcess:
            logger.debug(f" * Processing config file {fileToProcess}")
            fileName = path.basename(fileToProcess)

            # Load the file
            with open(fileToProcess, "r") as file:
                data = file.read()

            # Add/update an entry to the secret data
            if "data" not in secretDict:
                secretDict["data"] = {}
            secretDict["data"][keyPrefix + fileName] = b64encode(data.encode("ascii")).decode("ascii")

        return secretDict
