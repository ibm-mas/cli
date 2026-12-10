#!/usr/bin/env python
# *****************************************************************************
# Copyright (c) 2025, 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

import sys
import logging
import logging.handlers
from prompt_toolkit import prompt, print_formatted_text, HTML
from prompt_toolkit.completion import WordCompleter

from halo import Halo

from ...cli import BaseApp
from ...validators import AiserviceInstanceIDValidator
from .argParser import upgradeArgParser

from mas.devops.ocp import createNamespace
from mas.devops.aiservice import listAiServiceInstances, getAiserviceChannel
from mas.devops.tekton import installOpenShiftPipelines, updateTektonDefinitions, launchAiServiceUpgradePipeline
from kubernetes.dynamic.exceptions import ResourceNotFoundError

logger = logging.getLogger(__name__)

LLM_PARAMS = [
    "aiservice_llm_provider",
    "aiservice_llm_api_format",
    "aiservice_watsonxai_url",
    "aiservice_llm_model_id",
    "aiservice_llm_client_id",
    "aiservice_llm_client_secret",
    "aiservice_llm_refresh_token",
]


class AiServiceUpgradeApp(BaseApp):
    def upgrade(self, argv):
        """
        Upgrade AI Service instance
        """
        args = upgradeArgParser.parse_args(args=argv)
        aiserviceInstanceId = args.aiservice_instance_id
        self.noConfirm = args.no_confirm
        self.skipPreCheck = args.skip_pre_check
        self.licenseAccepted = args.accept_license
        self.devMode = args.dev_mode

        # Skip pre-check flag: only rendered into the PipelineRun when set —
        # the pipeline's own default (empty) runs the pre-checks
        if args.skip_pre_check:
            self.setParam("skip_pre_check", "true")

        # LLM provider settings: only rendered into the PipelineRun when set —
        # the pipeline's own defaults (empty) leave the tenant secrets untouched
        for llmParam in LLM_PARAMS:
            if getattr(args, llmParam, None):
                self.setParam(llmParam, getattr(args, llmParam))

        if aiserviceInstanceId is None:
            self.printH1("Set Target OpenShift Cluster")
            # Connect to the target cluster
            self.connect()
        else:
            logger.debug("AI Service instance ID is set, so we assume already connected to the desired OCP")
            # Need to lookup target architecture because configDb2 will try to access self.architecture
            self.lookupTargetArchitecture()

        if self.dynamicClient is None:
            print_formatted_text(HTML("<Red>Error: Not successfully connected to a Kubernetes cluster.  See log file for details</Red>"))
            sys.exit(1)

        if aiserviceInstanceId is None:
            # Interactive mode
            self.printH1("AI Service Instance Selection")
            print_formatted_text(HTML("<LightSlateGrey>Select a AI Service instance to upgrade from the list below:</LightSlateGrey>"))
            try:
                aiserviceInstances = listAiServiceInstances(self.dynamicClient)
            except ResourceNotFoundError:
                aiserviceInstances = []
            aiserviceOptions = []

            if len(aiserviceInstances) == 0:
                print_formatted_text(HTML("<Red>Error: No AI Service instances detected on this cluster</Red>"))
                sys.exit(1)

            for aiservice in aiserviceInstances:
                instanceId = aiservice["metadata"]["name"]
                reconciledVersion = self.getReconciledVersion(aiservice)

                print_formatted_text(HTML(f"- <u>{instanceId}</u> v{reconciledVersion}"))
                aiserviceOptions.append(instanceId)

            aiserviceCompleter = WordCompleter(aiserviceOptions)
            print()
            aiserviceInstanceId = prompt(
                HTML("<Yellow>Enter AI Service instance ID: </Yellow>"),
                completer=aiserviceCompleter,
                validator=AiserviceInstanceIDValidator(),
                validate_while_typing=False,
            )

        # The instance ID is a PipelineRun param: write it into params as
        # soon as it is resolved
        self.setParam("aiservice_instance_id", aiserviceInstanceId)

        currentAiserviceChannel = getAiserviceChannel(self.dynamicClient, aiserviceInstanceId)
        if currentAiserviceChannel is not None:
            if self.devMode:
                # this enables upgrade of custom channel for AI service
                nextAiserviceChannel = prompt(HTML("<Yellow>Custom channel</Yellow> "))
            else:
                if currentAiserviceChannel not in self.upgrade_path:
                    self.fatalError(f"No upgrade available, {aiserviceInstanceId} is are already on the latest release {currentAiserviceChannel}")
                nextAiserviceChannel = self.upgrade_path[currentAiserviceChannel]

            # The next channel is a PipelineRun param: write it into params
            # here, where it is resolved — the launch path must make no
            # decisions of its own
            self.setParam("aiservice_channel", nextAiserviceChannel)

        # Interactive mode: offer to switch the LLM provider as part of the upgrade
        if args.aiservice_instance_id is None and not self.noConfirm and "aiservice_llm_provider" not in self.params:
            self.printH1("LLM Provider Integration")
            self.printDescription(
                [
                    "Optionally switch to another LLM provider as part of the upgrade, for example Google GEAP.",
                    "Only the LLM settings in the existing tenant secrets are changed; the watsonx.ai credentials are kept.",
                    "",
                    "The OAuth client ID, client secret and refresh token must all be provided together.",
                    "",
                ]
            )
            if self.yesOrNo("Configure an LLM provider"):
                self.promptForString("LLM provider, e.g. geap (optional)", "aiservice_llm_provider")
                self.promptForString("LLM API format, e.g. openai (optional)", "aiservice_llm_api_format")
                self.promptForString("LLM base URL of the new provider (optional)", "aiservice_watsonxai_url")
                self.promptForString("LLM model ID (optional)", "aiservice_llm_model_id")
                self.promptForString("LLM OAuth client ID (optional)", "aiservice_llm_client_id")
                self.promptForString("LLM OAuth client secret (optional)", "aiservice_llm_client_secret", isPassword=True)
                self.promptForString("LLM OAuth refresh token (optional)", "aiservice_llm_refresh_token", isPassword=True)

        # Empty answers must not be sent to the pipeline: drop them so nothing is blanked out
        for llmParam in [p for p in LLM_PARAMS if p in self.params and not self.params[p]]:
            del self.params[llmParam]

        llmOAuth = [self.params.get(p) for p in ["aiservice_llm_client_id", "aiservice_llm_client_secret", "aiservice_llm_refresh_token"]]
        if any(llmOAuth) and not all(llmOAuth):
            self.fatalError("--llm-client-id, --llm-client-secret and --llm-refresh-token must all be provided together")
        if any(p in self.params for p in LLM_PARAMS) and "aiservice_llm_provider" not in self.params:
            self.fatalError("--llm-provider is required when any other LLM option is set")

        if not self.licenseAccepted and not self.devMode:
            self.printH1("License Terms")
            self.printDescription(["To continue with the upgrade, you must accept the license terms:", self.licenses[nextAiserviceChannel]])

            if self.noConfirm:
                self.fatalError("You must accept the license terms with --accept-license when using the --no-confirm flag")
            else:
                if not self.yesOrNo("Do you accept the license terms"):
                    exit(1)

        self.printH1("Review Settings")
        print_formatted_text(HTML(f"<LightSlateGrey>AI Service Instance ID ..................... {aiserviceInstanceId}</LightSlateGrey>"))
        print_formatted_text(HTML(f"<LightSlateGrey>Current AI Service Channel ............. {currentAiserviceChannel}</LightSlateGrey>"))
        print_formatted_text(HTML(f"<LightSlateGrey>Next AI Service Channel ................ {nextAiserviceChannel}</LightSlateGrey>"))
        print_formatted_text(HTML(f"<LightSlateGrey>Skip Pre-Upgrade Checks ......... {self.skipPreCheck}</LightSlateGrey>"))
        if "aiservice_llm_provider" in self.params:
            print_formatted_text(HTML(f"<LightSlateGrey>LLM Provider ........................... {self.params['aiservice_llm_provider']}</LightSlateGrey>"))
            if "aiservice_llm_api_format" in self.params:
                print_formatted_text(
                    HTML(f"<LightSlateGrey>LLM API Format ......................... {self.params['aiservice_llm_api_format']}</LightSlateGrey>")
                )
            if "aiservice_watsonxai_url" in self.params:
                print_formatted_text(HTML(f"<LightSlateGrey>LLM Base URL .......................... {self.params['aiservice_watsonxai_url']}</LightSlateGrey>"))
            if "aiservice_llm_model_id" in self.params:
                print_formatted_text(HTML(f"<LightSlateGrey>LLM Model ID ........................... {self.params['aiservice_llm_model_id']}</LightSlateGrey>"))
            if "aiservice_llm_client_id" in self.params:
                print_formatted_text(HTML("<LightSlateGrey>LLM OAuth Credentials .................. ************</LightSlateGrey>"))

        if not self.noConfirm:
            print()
            continueWithUpgrade = self.yesOrNo("Proceed with these settings")

        if self.noConfirm or continueWithUpgrade:
            self.createTektonFileWithDigest()

            self.printH1("Launch Upgrade")
            pipelinesNamespace = f"aiservice-{aiserviceInstanceId}-pipelines"

            with Halo(text="Validating OpenShift Pipelines installation", spinner=self.spinner) as h:
                if installOpenShiftPipelines(self.dynamicClient):
                    h.stop_and_persist(symbol=self.successIcon, text="OpenShift Pipelines Operator is installed and ready to use")
                else:
                    h.stop_and_persist(symbol=self.successIcon, text="OpenShift Pipelines Operator installation failed")
                    self.fatalError("Installation failed")

            with Halo(text=f"Preparing namespace ({pipelinesNamespace})", spinner=self.spinner) as h:
                createNamespace(self.dynamicClient, pipelinesNamespace)
                h.stop_and_persist(symbol=self.successIcon, text=f"Namespace is ready ({pipelinesNamespace})")

            with Halo(text=f"Installing latest Tekton definitions (v{self.version})", spinner=self.spinner) as h:
                updateTektonDefinitions(self.dynamicClient, pipelinesNamespace, self.tektonDefsPath)
                h.stop_and_persist(symbol=self.successIcon, text=f"Latest Tekton definitions are installed (v{self.version})")

            with Halo(text="Submitting PipelineRun for {aiserviceInstanceId} upgrade", spinner=self.spinner) as h:
                # Every PipelineRun param is already in self.params — written
                # at its origin (instance selection / arg parse / channel
                # resolution); no decisions are made here
                pipelineURL = launchAiServiceUpgradePipeline(self.dynamicClient, params=self.params)
                if pipelineURL is not None:
                    h.stop_and_persist(symbol=self.successIcon, text=f"PipelineRun for {aiserviceInstanceId} upgrade submitted")
                    print_formatted_text(HTML(f"\nView progress:\n  <Cyan><u>{pipelineURL}</u></Cyan>\n"))
                else:
                    h.stop_and_persist(
                        symbol=self.failureIcon, text=f"Failed to submit PipelineRun for {aiserviceInstanceId} upgrade, see log file for details"
                    )
                    print()
