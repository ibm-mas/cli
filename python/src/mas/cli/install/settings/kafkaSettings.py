# *****************************************************************************
# Copyright (c) 2024, 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

from typing import TYPE_CHECKING, Dict, List, NoReturn
from os import path
from prompt_toolkit import print_formatted_text

if TYPE_CHECKING:
    from prompt_toolkit.completion import WordCompleter
    from prompt_toolkit.validation import Validator


class KafkaSettingsMixin:
    if TYPE_CHECKING:
        # Attributes from BaseApp and other mixins
        params: Dict[str, str]
        installIoT: bool
        installManage: bool
        showAdvancedOptions: bool
        localConfigDir: str | None
        enableKafkaImageProcessor: bool

        # Methods from BaseApp
        def setParam(self, param: str, value: str) -> None: ...

        def getParam(self, param: str) -> str: ...

        def fatalError(self, message: str, exception: Exception | None = None) -> NoReturn: ...

        # Methods from PrintMixin
        def printH1(self, message: str) -> None: ...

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

        def promptForListSelect(self, message: str, options: List[str], param: str | None = None, default: int | None = None) -> str: ...

        # Methods from other mixins
        def selectLocalConfigDir(self) -> None: ...

    def _requiresKafkaIoT(self) -> bool:
        return self.installIoT

    def _getKafkaRequirements(self) -> List[str]:
        requirements = []
        if self._requiresKafkaIoT():
            requirements.append("Maximo IoT")
        if self.enableKafkaImageProcessor:
            requirements.append("Manage Civil Infrastructure (9.2+) Kafka Image Processor")
        return requirements

    def configKafka(self) -> None:
        requirements = self._getKafkaRequirements()

        if requirements:
            self.printH1("Configure Kafka")

            # Build description based on what requires Kafka
            hasIoT = self._requiresKafkaIoT()
            hasImageProcessor = self.enableKafkaImageProcessor

            description = []
            if hasIoT and hasImageProcessor:
                description.append("Maximo IoT and Manage Civil Infrastructure Kafka Image Processor require a shared system-scope Kafka instance")
            elif hasIoT:
                description.append("Maximo IoT requires a shared system-scope Kafka instance")
            elif hasImageProcessor:
                description.append("Manage Civil Infrastructure Kafka Image Processor requires a shared system-scope Kafka instance")

            description.extend(
                [
                    "Supported Kafka providers: Strimzi, Red Hat AMQ Streams, IBM Cloud Event Streams, AWS MSK and Confluent Kafka",
                    "You may also choose to configure MAS to use an existing Kafka instance by providing a pre-existing configuration file",
                ]
            )

            self.printDescription(description)
            if self.yesOrNo("Create system Kafka instance using one of the supported providers"):
                self.setParam("kafka_action_system", "install")

                if self.showAdvancedOptions:
                    self.printDescription(
                        [
                            "",
                            "Kafka Provider:",
                            "  1. Strimzi (opensource)",
                            "  2. Red Hat AMQ Streams (requires a separate license)",
                            "  3. IBM Cloud Event Streams (paid IBM Cloud service)",
                            "  4. AWS MSK (paid AWS service)",
                            "  5. Confluent Kafka",
                        ]
                    )
                    self.promptForListSelect("Select Kafka provider", ["strimzi", "redhat", "ibm", "aws", "confluent"], "kafka_provider")
                else:
                    self.setParam("kafka_provider", "strimzi")

                if self.getParam("kafka_provider") == "strimzi":
                    self.printDescription(
                        [
                            "",
                            "Strimzi: Cluster Version",
                            "The version of the Strimzi operator available on your cluster will determine the supported versions of Kafka that can be deployed.",
                            " - If you are using the latest available operator catalog then the default version below can be accepted",
                            " - If you are using older operator catalogs (e.g. in a disconnected install) you should confirm the supported versions in your OperatorHub",
                        ]
                    )
                    if self.showAdvancedOptions:
                        self.promptForString("Strimzi namespace", "kafka_namespace", default="strimzi")
                    self.promptForString("Kafka version", "kafka_version", default="3.9.0")

                elif self.getParam("kafka_provider") == "redhat":
                    self.printDescription(
                        [
                            "",
                            "Red Hat AMQ Streams: Cluster Version",
                            "The version of the Red Hat AMQ Streams operator available on your cluster will determine the supported versions of Kafka that can be deployed.",
                            " - If you are using the latest available operator catalog then the default version below can be accepted",
                            " - If you are using older operator catalogs (e.g. in a disconnected install) you should confirm the supported versions in your OperatorHub",
                        ]
                    )
                    self.promptForString("Install namespace", "kafka_namespace", default="amq-streams")
                    self.promptForString("Kafka version", "kafka_version", default="3.8.0")

                elif self.getParam("kafka_provider") == "ibm":
                    print()
                    self.promptForString("IBM Cloud API Key", "ibmcloud_apikey", isPassword=True)
                    self.promptForString("IBM Event Streams resource group" "eventstreams_resourcegroup", default="Default")
                    self.promptForString("IBM Event Streams instance name", "eventstreams_name", default=f"eventstreams-{self.getParam('mas_instance_id')}")
                    self.promptForString("IBM Event Streams location", "eventstreams_location", default="us-east")

                elif self.getParam("kafka_provider") == "aws":
                    self.printDescription(
                        [
                            "",
                            "While provisioning the AWS MSK instance, you will be required to provide the AWS Virtual Private Cloud ID and subnet details",
                            "where your instance will be deployed to properly configure inbound and outbound connectivity.",
                            "You should be able to find these information inside your VPC and subnet configurations in the target AWS account.",
                            "For more details about AWS subnet/CIDR configuration, refer: <Orange><u>https://docs.aws.amazon.com/vpc/latest/userguide/subnet-sizing.html</u></Orange>",
                        ]
                    )
                    self.promptForString("AWS Access Key ID", "aws_access_key_id", isPassword=True)
                    self.promptForString("AWS Secret Access Key" "aws_secret_access_key", isPassword=True)
                    self.promptForString("AWS Region", "aws_region", default="us-east-1")
                    self.promptForString("Virtual Private Cloud (VPC) ID", "vpc_id")
                    self.promptForString("MSK Instance Username", "aws_kafka_user_name", default="masuser")
                    self.promptForString("MSK Instance Password", "aws_kafka_user_password", isPassword=True)
                    self.promptForString("MSK Instance Type", "aws_msk_instance_type", default="kafka.m5.large")
                    self.promptForString("MSK Total Number of Broker Nodes", "aws_msk_instance_number", default="3")
                    self.promptForString("MSK Storage Size (in GB)", "aws_msk_volume_size", default="100")
                    self.promptForString("Availability Zone 1 CIDR", "aws_msk_cidr_az1")
                    self.promptForString("Availability Zone 2 CIDR", "aws_msk_cidr_az2")
                    self.promptForString("Availability Zone 3 CIDR", "aws_msk_cidr_az3")
                    self.promptForString("Ingress CIDR", "aws_msk_ingress_cidr")
                    self.promptForString("Egress CIDR", "aws_msk_egress_cidr")

                elif self.getParam("kafka_provider") == "confluent":
                    self.printDescription(
                        [
                            "",
                            "Confluent Kafka:",
                            "Provide the bootstrap broker server endpoints and API credentials for Confluent Kafka.",
                            "Authentication uses SASL mechanism SCRAM-SHA-512.",
                        ]
                    )
                    self.promptForString("Confluent Bootstrap Servers", "confluent_bootstrap_servers")
                    self.promptForString("Confluent API Key / Username", "confluent_api_key")
                    self.promptForString("Confluent API Secret / Password", "confluent_api_secret", isPassword=True)
                    if self.showAdvancedOptions:
                        self.promptForString("Confluent SASL Mechanism", "confluent_sasl_mechanism", default="SCRAM-SHA-512")
                        self.promptForString("Confluent Cluster Name", "confluent_cluster_name", default="confluent")
                        self.promptForString("Confluent CA Certificate (optional PEM content)", "confluent_ca_cert", default="")
                    else:
                        self.setParam("confluent_sasl_mechanism", "SCRAM-SHA-512")
                        self.setParam("confluent_cluster_name", "confluent")
            else:
                self.setParam("kafka_action_system", "byo")
                self.selectLocalConfigDir()
                instanceId = self.getParam("mas_instance_id")

                # Check if a configuration already exists
                assert self.localConfigDir is not None, "localConfigDir must be set"
                kafkaCfgFile = path.join(self.localConfigDir, f"kafka-{instanceId}-system.yaml")
                print_formatted_text(f"Searching for system kafka configuration file in {kafkaCfgFile} ...")
                if path.exists(kafkaCfgFile):
                    print_formatted_text(f"Provided Kafka configuration file {kafkaCfgFile} will be applied")
                else:
                    self.fatalError(
                        f"Kafka configuration file does not exist: '{kafkaCfgFile}'.  In order to continue, provide an existing Kafka configuration file or choose one of the supported Kafka providers to be installed"
                    )
