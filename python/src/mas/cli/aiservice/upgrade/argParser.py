# *****************************************************************************
# Copyright (c) 2025, 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

import argparse

from ... import __version__ as packageVersion
from ...cli import getHelpFormatter

upgradeArgParser = argparse.ArgumentParser(
    prog="mas aiservice-upgrade",
    description="\n".join(
        [
            f"IBM Maximo Application Suite Admin CLI v{packageVersion}",
            "Upgrade AI Service by configuring and launching the AI Service Upgrade Tekton Pipeline.\n",
            "Interactive Mode:",
            "Omitting the --aiservice-instance-id option will trigger an interactive prompt",
        ]
    ),
    epilog="Refer to the online documentation for more information: https://ibm-mas.github.io/cli/",
    formatter_class=getHelpFormatter(),
    add_help=False,
)

masArgGroup = upgradeArgParser.add_argument_group("MAS Instance Selection")
masArgGroup.add_argument("--aiservice-instance-id", required=False, help="The AI Service Instance ID to be upgraded")

llmArgGroup = upgradeArgParser.add_argument_group("LLM Provider (optional, merged into the existing tenant secrets)")
llmArgGroup.add_argument(
    "--llm-provider", dest="aiservice_llm_provider", required=False, help="Name of the LLM provider to switch to, for example 'geap' or 'aws-bedrock-mantle'"
)
llmArgGroup.add_argument(
    "--llm-api-format",
    dest="aiservice_llm_api_format",
    required=False,
    help="API format the LLM provider speaks, for example 'openai' (used together with --llm-provider)",
)
llmArgGroup.add_argument(
    "--watsonxai-url",
    dest="aiservice_watsonxai_url",
    required=False,
    help="Base URL of the LLM provider endpoint, stored in the existing wx_url key (used together with --llm-provider)",
)
llmArgGroup.add_argument("--llm-model-id", dest="aiservice_llm_model_id", required=False, help="Model ID to use with the LLM provider")
llmArgGroup.add_argument("--llm-client-id", dest="aiservice_llm_client_id", required=False, help="OAuth client ID for the LLM provider")
llmArgGroup.add_argument("--llm-client-secret", dest="aiservice_llm_client_secret", required=False, help="OAuth client secret for the LLM provider")
llmArgGroup.add_argument("--llm-refresh-token", dest="aiservice_llm_refresh_token", required=False, help="OAuth refresh token for the LLM provider")

otherArgGroup = upgradeArgParser.add_argument_group("More")
otherArgGroup.add_argument(
    "--skip-pre-check",
    required=False,
    action="store_true",
    default=False,
    help="Disable the 'pre-upgrade-check' and 'post-upgrade-verify' tasks in the upgrade pipeline",
)
otherArgGroup.add_argument(
    "--no-confirm",
    required=False,
    action="store_true",
    default=False,
    help="Launch the upgrade without prompting for confirmation",
)
otherArgGroup.add_argument("--accept-license", action="store_true", default=False, help="Accept all license terms without prompting")
otherArgGroup.add_argument(
    "--dev-mode",
    required=False,
    action="store_true",
    default=False,
    help="Configure upgrade for development mode",
)
otherArgGroup.add_argument("--slack-token", dest="slack_token", required=False, help="Slack bot token for sending pipeline notifications")
otherArgGroup.add_argument(
    "--slack-channel", dest="slack_channel", required=False, help="Slack channel(s) for notifications (comma-separated for multiple channels)"
)
otherArgGroup.add_argument(
    "-h",
    "--help",
    action="help",
    default=False,
    help="Show this help message and exit",
)
