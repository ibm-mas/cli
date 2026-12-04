# *****************************************************************************
# Copyright (c) 2025, 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

requiredParams = [
    # MAS
    "mas_catalog_version",
    # Storage classes
    "storage_class_rwo",
    "storage_class_rwx",
    # Entitlement
    "ibm_entitlement_key",
    # DRO
    "dro_contact_email",
    "dro_contact_firstname",
    "dro_contact_lastname",
]

optionalParams = [
    # Pipeline
    "image_pull_policy",
    "service_account_name",
    # Catalogue
    "mas_catalog_digest",
    # SLS
    "sls_namespace",
    # DRO
    "dro_namespace",
    # Database - External (Oracle/SQL Server/DB2)
    "aiservice_db_jdbc_url",
    "aiservice_db_username",
    "aiservice_db_password",
    "aiservice_db_ca_cert",
    # Database - Installation choice
    "install_db2",
    "db2_action_aiservice",
    # Db2 - In-cluster installation
    "db2_action_system",
    "db2_action_manage",
    "db2_action_facilities",
    "db2_type",
    "db2_timezone",
    "db2_namespace",
    "db2_channel",
    "db2_affinity_key",
    "db2_affinity_value",
    "db2_tolerate_key",
    "db2_tolerate_value",
    "db2_tolerate_effect",
    "db2_cpu_requests",
    "db2_cpu_limits",
    "db2_memory_requests",
    "db2_memory_limits",
    "db2_backup_storage_size",
    "db2_data_storage_size",
    "db2_logs_storage_size",
    "db2_meta_storage_size",
    "db2_temp_storage_size",
    # Dev Mode
    "artifactory_username",
    "artifactory_token",
    # ODH
    "aiservice_odh_model_deployment_type",
    # RHOAI
    "aiservice_rhoai_model_deployment_type",
    "rhoai_channel",
    "rhoai",
    # AI Service
    "aiservice_s3_accesskey",
    "aiservice_s3_secretkey",
    "aiservice_s3_host",
    "aiservice_s3_port",
    "aiservice_s3_ssl",
    "aiservice_s3_region",
    "aiservice_s3_bucket_prefix",
    "aiservice_s3_tenants_bucket",
    "aiservice_s3_templates_bucket",
    "aiservice_watsonxai_apikey",
    "aiservice_watsonxai_url",
    "aiservice_watsonxai_project_id",
    "aiservice_watsonx_action",
    "aiservice_watsonxai_ca_crt",
    "aiservice_watsonxai_deployment_id",
    "aiservice_watsonxai_space_id",
    "aiservice_watsonxai_instance_id",
    "aiservice_watsonxai_username",
    "aiservice_watsonxai_version",
    "aiservice_watsonxai_on_prem",
    "aiservice_instance_id",
    "aiservice_watsonxai_instance_id",
    "aiservice_watsonxai_verify",
    "aiservice_llm_provider",
    "aiservice_llm_api_format",
    "aiservice_llm_model_id",
    "aiservice_llm_client_id",
    "aiservice_llm_client_secret",
    "aiservice_llm_refresh_token",
    "minio_root_user",
    "minio_root_password",
    "tenant_entitlement_type",
    "tenant_entitlement_start_date",
    "tenant_entitlement_end_date",
    "rsl_ca_crt",
    "environment_type",
    "configure_aiassistant",
    # Certificate Issuer
    "aiservice_certificate_issuer",
    # Enable IPv6 networking
    "enable_ipv6",
    # Slack
    "slack_token",
    "slack_channel",
    # DNS Providers
    "dns_provider",
    "aiservice_domain",
    "ocp_ingress",
    # CIS
    "cis_email",
    "cis_apikey",
    "cis_crn",
    "cis_subdomain",
    "cis_service_name",
    "cis_enhanced_security",
    "update_dns_entries",
    "override_edge_certs",
    "cis_proxy",
    "cis_waf",
    "delete_wildcards",
    # AWS Route53
    "aws_access_key_id",
    "aws_secret_access_key",
    "route53_hosted_zone_name",
    "route53_hosted_zone_region",
    "route53_subdomain",
    "route53_email",
    # OCP Ingress
    "ocp_ingress_tls_secret_name",
]
