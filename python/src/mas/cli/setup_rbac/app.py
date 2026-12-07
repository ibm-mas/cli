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

import logging
from os import path
from halo import Halo

from ..cli import BaseApp
from .argParser import setupRBACArgParser
from mas.devops.mas import getInstalledApps, getMasChannel
from mas.devops.tekton import prepareInstallRBAC

logger = logging.getLogger(__name__)


class SetupRBACApp(BaseApp):
    def _rbacBundleDir(self, action: str) -> str:
        """Return the directory of the RBAC bundle for the MAS command (action) the RBAC is being created for."""
        return {"install": self.installRBACDir, "upgrade": self.upgradeRBACDir}[action]

    def setupRBAC(self, argv):
        """
        Create the minimal RBAC resources for a MAS command (--action install or upgrade).
        This is intended to be used in cases where the user does not have permissions to create RBAC resources in the cluster.
        The cluster admin creates the necessary RBAC resources for them before they run the command.
        """
        self.args = setupRBACArgParser.parse_args(args=argv)
        self.noConfirm = self.args.no_confirm

        action = self.args.action
        instanceId = self.args.mas_instance_id
        pipelineNamespace = f"mas-{instanceId}-pipelines"

        # The bundles follow one naming pattern, so the names can be derived from the action:
        # mas-<id>-<action>-user, mas-<id>-<action>-pipeline and mas-<id>-<action>-token
        userSA = f"mas-{instanceId}-{action}-user"
        pipelineSA = f"mas-{instanceId}-{action}-pipeline"
        tokenSecret = f"mas-{instanceId}-{action}-token"

        self.printH1("Set Target OpenShift Cluster")
        self.connect()

        # Upgrade operates on an existing instance, so only the applications actually installed are included (the namespaces of
        # the others do not exist).  Core is always present and is always part of the list.  Install creates everything, since
        # the applications are not installed yet.
        apps = None
        manageFoundation = False
        if action == "upgrade":
            apps = getInstalledApps(self.dynamicClient, instanceId)

            # A 9.0.x instance without Manage is upgraded to 9.1.x by installing Manage Foundation as part of the upgrade pipeline
            # (see should_install_manage_foundation in mas upgrade), which needs permissions that no other upgrade does
            currentChannel = getMasChannel(self.dynamicClient, instanceId)
            manageFoundation = currentChannel is not None and currentChannel.startswith("9.0") and "manage" not in apps

        self.printH1(f"Create RBAC resources for MAS {action}")
        self.printDescription(
            [
                f"This will apply the minimal {action} RBAC bundle for the target MAS instance.",
                f"The bundle creates the fine-grained service accounts used to run 'mas {action}' and the {action} pipeline.",
            ]
        )
        self.printSummary("Action", action)
        self.printSummary("Instance ID", instanceId)
        self.printSummary("Pipeline Namespace", pipelineNamespace)
        self.printSummary("User Service Account", userSA)
        self.printSummary("Pipeline Service Account", pipelineSA)
        self.printSummary("Applications", ",".join(apps) if apps is not None else "all")
        if action == "upgrade":
            self.printSummary("Manage Foundation install", "included" if manageFoundation else "not required")

        with Halo(text=f"Applying RBAC resources for {instanceId}...", spinner=self.spinner) as h:
            prepareInstallRBAC(
                dynClient=self.dynamicClient,
                namespace=pipelineNamespace,
                instanceId=instanceId,
                installRBACDir=self._rbacBundleDir(action),
                apps=apps,
            )
            if manageFoundation:
                prepareInstallRBAC(
                    dynClient=self.dynamicClient,
                    namespace=pipelineNamespace,
                    instanceId=instanceId,
                    installRBACDir=path.join(self._rbacBundleDir(action), "manage-foundation"),
                )
            h.stop_and_persist(symbol=self.successIcon, text=f"{action.capitalize()} RBAC is ready for {instanceId}")

        self.printH1("Next Steps")
        self.printDescription(
            [
                f"The RBAC resources for the {action} pipeline have been created. "
                f"Use the service accounts created by this command to run MAS {action} without relying on cluster-admin permissions."
            ]
        )
        self.printHighlight(
            [
                f"1. Log in using the token in secret '{tokenSecret}' (namespace '{pipelineNamespace}') of the '{userSA}' service account",
                f"2. Run 'mas {action}' with the '--service-account {pipelineSA}' flag to use the '{pipelineSA}' service account for the {action} pipeline",
            ]
        )
