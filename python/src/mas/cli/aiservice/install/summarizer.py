# *****************************************************************************
# Copyright (c) 2025, 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

import logging
import yaml
from mas.devops.ocp import getConsoleURL

logger = logging.getLogger(__name__)


class aiServiceInstallSummarizerMixin:
    def ocpSummary(self) -> None:
        self.printH2("Pipeline Configuration")
        self.printParamSummary("Service Account", "service_account_name")
        self.printParamSummary("Image Pull Policy", "image_pull_policy")
        self.printSummary("Skip Pre-Install Healthcheck", "Yes" if self.getParam("skip_pre_check") == "true" else "No")

        self.printH2("OpenShift Container Platform")
        self.printSummary("Worker Node Architecture", self.architecture)
        self.printSummary("Storage Class Provider", self.storageClassProvider)
        self.printParamSummary("ReadWriteOnce Storage Class", "storage_class_rwo")
        self.printParamSummary("ReadWriteMany Storage Class", "storage_class_rwx")

        self.printParamSummary("Certificate Manager", "cert_manager_provider")
        self.printParamSummary("Cluster Ingress Certificate Secret", "ocp_ingress_tls_secret_name")

    def aiServiceSummary(self) -> None:
        self.printH2("Maximo Operator Catalog")
        self.printParamSummary("Catalog Version", "mas_catalog_version")
        # We only list the digest if it's specified (primary use case is when running development builds in airgap environments)
        if self.getParam("mas_catalog_digest") != "":
            self.printParamSummary("Catalog Digest", "mas_catalog_digest")

        self.printH2("IBM Container Registry")
        self.printParamSummary("IBM Entitled Registry", "mas_icr_cp")
        self.printParamSummary("IBM Open Registry", "mas_icr_cpopen")

        self.printH2("AI Service")
        self.printParamSummary("Release", "aiservice_channel")
        self.printParamSummary("Instance ID", "aiservice_instance_id")
        self.printParamSummary("Environment Type", "environment_type")
        self.printSummary("AI Data Science Platform", "Red Hat OpenShift AI (RHOAI)" if self.getParam("rhoai") == "true" else "Open Data Hub (ODH)")

        if "aiservice_domain" in self.params:
            print()
            self.printParamSummary("Domain Name", "aiservice_domain")
            self.printParamSummary("DNS Provider", "dns_provider")
            self.printParamSummary("Certificate Issuer", "aiservice_certificate_issuer")

            if self.getParam("ocp_ingress") != "":
                self.printParamSummary("OCP Ingress", "ocp_ingress")
            if self.getParam("dns_provider") == "cis":
                self.printParamSummary("CIS e-mail", "cis_email")
                self.printParamSummary("CIS API Key", "cis_apikey")
                self.printParamSummary("CIS CRN", "cis_crn")
                self.printParamSummary("CIS subdomain", "cis_subdomain")
                self.printSummary("Enhanced Security", "Yes" if self.getParam("cis_enhanced_security") == "true" else "No")
                if self.getParam("cis_enhanced_security") == "true":
                    self.printParamSummary("CIS Service Name", "cis_service_name")
                    self.printSummary("Update Existing DNS Entries", "Yes" if self.getParam("update_dns_entries") == "true" else "No")
                    self.printSummary("WAF Enabled", "Yes" if self.getParam("cis_waf") == "true" else "No")
                    self.printSummary("Proxy Enabled", "Yes" if self.getParam("cis_proxy") == "true" else "No")
                    self.printSummary("Delete Wildcard DNS Entries", "Yes" if self.getParam("delete_wildcards") == "true" else "No")
                    self.printSummary("Override Edge Certificates", "Yes" if self.getParam("override_edge_certs") == "true" else "No")
            elif self.getParam("dns_provider") == "route53":
                self.printParamSummary("Route 53 e-mail", "route53_email")
                self.printParamSummary("Route 53 hosted zone name", "route53_hosted_zone_name")
                self.printParamSummary("Route 53 hosted zone region", "route53_hosted_zone_region")
                self.printParamSummary("Route 53 subdomain", "route53_subdomain")
            elif self.getParam("dns_provider") == "":
                pass

        print()
        self.printParamSummary("Configure AI Service to run in IPv6 mode", "enable_ipv6")

        self.printH2("AI Service Tenant Configuration")
        self.printParamSummary("Entitlement Type", "tenant_entitlement_type")
        self.printParamSummary("Start Date", "tenant_entitlement_start_date")
        self.printParamSummary("End Date", "tenant_entitlement_end_date")

        if self.aiserviceTenantSchedulingConfigFileLocal:
            self.printSummary("Scheduling configuration file", self.aiserviceTenantSchedulingConfigFileLocal)

        if self.aiserviceTenantOperatorConfigFileLocal:
            self.printSummary("Tenant operator configuration file", self.aiserviceTenantOperatorConfigFileLocal)

        self.printH2("S3 Configuration")
        # self.printParamSummary("Storage provider", "aiservice_s3_provider")
        if self.getParam("minio_root_user") is not None and self.getParam("minio_root_user") != "":
            self.printParamSummary("Minio Root Username", "minio_root_user")
        print()
        self.printParamSummary("Host", "aiservice_s3_host")
        self.printParamSummary("Port", "aiservice_s3_port")
        self.printParamSummary("SSL Enabled", "aiservice_s3_ssl")
        self.printParamSummary("Region", "aiservice_s3_region")
        self.printParamSummary("Bucket Prefix", "aiservice_s3_bucket_prefix")
        self.printParamSummary("Templates Bucket Name", "aiservice_s3_templates_bucket")
        self.printParamSummary("Tenants Bucket Name", "aiservice_s3_tenants_bucket")

        self.printH2("IBM WatsonX")
        self.printParamSummary("URL", "aiservice_watsonxai_url")
        self.printParamSummary("Project ID", "aiservice_watsonxai_project_id")

        if self.getParam("aiservice_llm_client_id") != "":
            self.printH2("LLM Provider")
            self.printParamSummary("Provider", "aiservice_llm_provider")
            self.printParamSummary("API Format", "aiservice_llm_api_format")
            self.printParamSummary("Model ID", "aiservice_llm_model_id")
            self.printParamSummary("OAuth Client ID", "aiservice_llm_client_id")

    def db2Summary(self) -> None:
        self.printH2("Database Configuration")

        db2_action = self.getParam("db2_action_aiservice")

        if db2_action == "byo":
            # External database
            jdbc_url = self.getParam("aiservice_db_jdbc_url")
            if jdbc_url:
                # Determine database type from JDBC URL
                if "oracle" in jdbc_url.lower():
                    db_type = "External Database (Oracle)"
                # elif "sqlserver" in jdbc_url.lower():
                #     db_type = "External Database (SQL Server)"
                # elif "db2" in jdbc_url.lower():
                #     db_type = "External Database (DB2)"
                else:
                    db_type = "External Database"

                self.printSummary("Database Type", db_type)
                self.printParamSummary("JDBC URL", "aiservice_db_jdbc_url")
                self.printParamSummary("Username", "aiservice_db_username")
                # Don't print password for security
                if self.getParam("aiservice_db_ca_cert"):
                    self.printSummary("CA Certificate", "Provided")
        else:
            # In-cluster DB2 deployment (default when db2_action="install" or not set)
            self.printSummary("Database Type", "In-cluster DB2")
            if self.getParam("db2_namespace") != "":
                self.printParamSummary("Install Namespace", "db2_namespace")
            if self.getParam("db2_channel") != "":
                self.printParamSummary("Subscription Channel", "db2_channel")

    def droSummary(self) -> None:
        self.printH2("IBM Data Reporter Operator (DRO) Configuration")
        self.printParamSummary("Contact e-mail", "dro_contact_email")
        self.printParamSummary("First name", "dro_contact_firstname")
        self.printParamSummary("Last name", "dro_contact_lastname")
        self.printParamSummary("Install Namespace", "dro_namespace")

    def slsSummary(self) -> None:
        self.printH2("IBM Suite License Service")
        self.printParamSummary("Namespace", "sls_namespace")
        if self.getParam("sls_action") == "install":
            self.printSummary("Subscription Channel", "3.x")
            self.printParamSummary("IBM Open Registry", "sls_icr_cpopen")
            if self.slsLicenseFileLocal:
                self.printSummary("License File", self.slsLicenseFileLocal)

    def mongoSummary(self) -> None:
        self.printH2("MongoDb")
        if self.getParam("mongodb_action") == "install":
            self.printSummary("Type", "MongoCE Operator")
            self.printParamSummary("Install Namespace", "mongodb_namespace")
        elif self.getParam("mongodb_action") == "byo":
            self.printSummary("Type", "BYO (mongodb-system.yaml)")
        else:
            self.fatalError(f"Unexpected value for mongodb_action parameter: {self.getParam('mongodb_action')}")

    def slackSummary(self) -> None:
        self.printH2("Slack Integration")
        if self.getParam("slack_channel") != "":
            self.printParamSummary("Slack Channel", "slack_channel")
        else:
            self.printSummary("Slack Channel", "Not Configured")

    def displayInstallSummary(self) -> None:
        self.printH1("Review Settings")
        self.printDescription(["Connected to:", f" - <u>{getConsoleURL(self.dynamicClient)}</u>"])

        logger.debug("PipelineRun parameters:")
        logger.debug(yaml.dump(self.params, default_flow_style=False))

        # Cluster Config & AI Service
        self.ocpSummary()
        self.aiServiceSummary()

        # Dependencies
        self.droSummary()
        self.slsSummary()
        self.mongoSummary()
        self.db2Summary()

        # Notification Integration
        self.slackSummary()
