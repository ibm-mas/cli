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
import re
import tempfile
from os import path
from halo import Halo

from ..cli import BaseApp
from .argParser import setupRBACArgParser
from .optional_update_rbac import OptionalUpdateManifest, detectOptionalUpdateManifests, namespaceExists, renderOptionalUpdateManifest
from mas.devops.mas import getInstalledApps, getMasChannel
from mas.devops.tekton import prepareInstallRBAC

logger = logging.getLogger(__name__)


class SetupRBACApp(BaseApp):
    def _rbacBundleDir(self, action: str) -> str:
        """Return the directory of the RBAC bundle for the MAS command (action) the RBAC is being created for."""
        return self._findRBACDir(action)

    def _resolveTargetApps(self, action: str, instanceId: str) -> list[str] | None:
        """
        Determine the list of applications to scope RBAC resources for.

        For new installations ('install'), returns None so all application RBAC resources are created.
        For 'uninstall', also returns None: the uninstall pipeline always works through every application, so RBAC is created
        for all of them.
        For cluster-wide commands ('update'), returns None as RBAC is cluster/namespace-scoped, not instance-scoped.
        For commands operating on existing instances ('upgrade', etc.), queries the cluster
        for installed applications to only apply RBAC for active namespaces.
        """
        if action in ("install", "uninstall", "update") or not instanceId:
            return None
        return getInstalledApps(self.dynamicClient, instanceId)

    def _checkManageFoundationRequirement(self, action: str, instanceId: str, apps: list[str] | None) -> bool:
        """
        Check if Manage Foundation RBAC is required.

        A 9.0.x instance without Manage is upgraded to 9.1.x by installing Manage Foundation
        as part of the upgrade pipeline (see should_install_manage_foundation in mas upgrade),
        which needs permissions that no other upgrade does.
        """
        if action != "upgrade":
            return False
        currentChannel = getMasChannel(self.dynamicClient, instanceId)
        return currentChannel is not None and currentChannel.startswith("9.0") and "manage" not in (apps or [])

    def applyManageFoundationRBAC(self, pipelineNamespace: str, instanceId: str, bundleDir: str) -> None:
        """Apply supplemental Manage Foundation RBAC bundle for 9.0.x upgrade path."""
        manageFoundationDir = path.join(bundleDir, "manage-foundation")
        if path.isdir(manageFoundationDir):
            prepareInstallRBAC(
                dynClient=self.dynamicClient,
                namespace=pipelineNamespace,
                instanceId=instanceId,
                installRBACDir=manageFoundationDir,
            )

    def applyAIServiceRBAC(self, pipelineNamespace: str, instanceId: str, aiserviceInstanceId: str, rbacDir: str | None = None) -> None:
        """
        Apply pipeline/aiservice.yaml, the optional RBAC used when AI Service is configured with 'mas install'.
        The file is not part of the standard kustomization. It needs the AI Service instance ID, which prepareInstallRBAC
        does not accept, so the ID is substituted into a temporary single-file bundle.
        """
        baseDir = rbacDir or self.installRBACDir
        aiserviceManifest = path.join(baseDir, "pipeline", "aiservice.yaml")
        if not path.isfile(aiserviceManifest):
            logger.warning(f"AI Service RBAC manifest not found at {aiserviceManifest}, skipping")
            return

        with open(aiserviceManifest, "r") as f:
            content = f.read().replace("{{ aiservice_instance_id }}", aiserviceInstanceId)
        with tempfile.TemporaryDirectory() as tmpDir:
            with open(path.join(tmpDir, "aiservice.yaml"), "w") as f:
                f.write(content)
            with open(path.join(tmpDir, "kustomization.yaml"), "w") as f:
                f.write("resources:\n  - aiservice.yaml\n")
            prepareInstallRBAC(dynClient=self.dynamicClient, namespace=pipelineNamespace, instanceId=instanceId, installRBACDir=tmpDir)

    def planOptionalUpdateRBAC(self, bundleDir: str) -> list[tuple[OptionalUpdateManifest, list[str]]]:
        """
        Find the optional update RBAC files (Db2, Kafka, MongoDB, ...) for the dependencies installed on the cluster, and render them.
        These files are not part of the update kustomization, because their RoleBindings need the dependency's namespace to exist.
        Each is rendered for the namespaces where the dependency was found, without creating those namespaces.

        Returns:
            list: A (manifest, rendered) pair for each dependency found.  rendered has one entry for each manifest to apply, and is
                empty when nothing in the file can be applied (for example when its namespace does not exist).
        """
        namespaceCache: dict[str, bool] = {}

        def exists(name: str) -> bool:
            if name not in namespaceCache:
                namespaceCache[name] = namespaceExists(self.dynamicClient, name)
            return namespaceCache[name]

        plan: list[tuple[OptionalUpdateManifest, list[str]]] = []
        for optional in detectOptionalUpdateManifests(self.dynamicClient):
            manifestPath = path.join(bundleDir, "pipeline", optional.manifest)
            if not path.isfile(manifestPath):
                logger.warning(f"Optional update RBAC manifest not found at {manifestPath}, skipping")
                continue

            with open(manifestPath, "r") as f:
                content = f.read()

            # Documents in a namespace where the dependency is not installed are not applied, even when that namespace exists
            def wanted(name: str, optional=optional) -> bool:
                return exists(name) and (optional.onlyNamespaces is None or name in optional.onlyNamespaces)

            # A namespace-specific file is applied once per namespace where the dependency was found
            rendered = [renderOptionalUpdateManifest(content, wanted, optional.defaultNamespace, ns) for ns in (optional.namespaces or [None])]
            plan.append((optional, [manifest for manifest in rendered if manifest]))
        return plan

    def applyOptionalUpdateRBAC(self, pipelineNamespace: str, plan: list[tuple[OptionalUpdateManifest, list[str]]]) -> None:
        """Apply the optional update RBAC files from planOptionalUpdateRBAC."""
        for optional, rendered in plan:
            for manifest in rendered:
                with tempfile.TemporaryDirectory() as tmpDir:
                    with open(path.join(tmpDir, optional.manifest), "w") as f:
                        f.write(manifest)
                    with open(path.join(tmpDir, "kustomization.yaml"), "w") as f:
                        f.write(f"resources:\n  - {optional.manifest}\n")
                    prepareInstallRBAC(dynClient=self.dynamicClient, namespace=pipelineNamespace, instanceId="", installRBACDir=tmpDir)
            if rendered:
                logger.info(f"Applied optional update RBAC {optional.manifest} for {optional.description}")

    def _applySupplementalRBAC(
        self,
        action: str,
        instanceId: str,
        pipelineNamespace: str,
        bundleDir: str,
        aiserviceInstanceId: str | None,
        manageFoundation: bool,
        optionalUpdatePlan: list[tuple[OptionalUpdateManifest, list[str]]],
    ) -> None:
        """Apply any action-specific supplemental RBAC bundles."""
        if action == "upgrade" and manageFoundation:
            self.applyManageFoundationRBAC(pipelineNamespace, instanceId, bundleDir)

        if action == "install" and aiserviceInstanceId and path.isfile(path.join(bundleDir, "pipeline", "aiservice.yaml")):
            self.applyAIServiceRBAC(pipelineNamespace, instanceId, aiserviceInstanceId, bundleDir)

        if action == "update":
            self.applyOptionalUpdateRBAC(pipelineNamespace, optionalUpdatePlan)

    def setupRBAC(self, argv):
        """
        Create the minimal RBAC resources for any MAS command (--action install, upgrade, update, etc.).
        This is intended to be used in cases where the user does not have permissions to create RBAC resources in the cluster.
        The cluster admin creates the necessary RBAC resources for them before they run the command.
        """
        self.args = setupRBACArgParser.parse_args(args=argv)
        self.noConfirm = self.args.no_confirm

        action = self.args.action
        instanceId = self.args.mas_instance_id
        aiserviceInstanceId = self.args.aiservice_instance_id

        if action != "update" and not instanceId:
            self.fatalError(f"-i/--mas-instance-id is required for action '{action}'")

        if action == "update":
            pipelineNamespace = "mas-pipelines"
            userSA = f"mas-{action}-user"
            pipelineSA = f"mas-{action}-pipeline"
            tokenSecret = f"mas-{action}-user-token"
        else:
            pipelineNamespace = f"mas-{instanceId}-pipelines"
            userSA = f"mas-{instanceId}-{action}-user"
            pipelineSA = f"mas-{instanceId}-{action}-pipeline"
            tokenSecret = f"mas-{instanceId}-{action}-token"

        bundleDir = self._rbacBundleDir(action)
        if not path.isfile(path.join(bundleDir, "kustomization.yaml")):
            self.fatalError(f"Could not find RBAC bundle for action '{action}' at '{bundleDir}'")

        if aiserviceInstanceId and not re.fullmatch(r"[a-z]([a-z0-9-]{1,10})[a-z0-9]", aiserviceInstanceId):
            self.fatalError(
                "Invalid AI Service instance ID: must be 3-12 characters, lowercase letters, numbers and hyphens, starting with a letter and ending with a letter or number"
            )

        self.printH1("Set Target OpenShift Cluster")
        self.connect()

        apps = self._resolveTargetApps(action, instanceId)
        manageFoundation = self._checkManageFoundationRequirement(action, instanceId, apps) if instanceId else False

        self.printH1(f"Create RBAC resources for MAS {action}")
        self.printDescription(
            [
                f"This will apply the minimal {action} RBAC bundle{' for the target MAS instance' if instanceId else ' for the target cluster'}.",
                f"The bundle creates the fine-grained service accounts used to run 'mas {action}' and the {action} pipeline.",
            ]
        )
        self.printSummary("Action", action)
        if instanceId:
            self.printSummary("Instance ID", instanceId)
        if aiserviceInstanceId:
            self.printSummary("AI Service Instance ID", aiserviceInstanceId)
        self.printSummary("Pipeline Namespace", pipelineNamespace)
        self.printSummary("User Service Account", userSA)
        self.printSummary("Pipeline Service Account", pipelineSA)
        if action != "update":
            self.printSummary("Applications", ",".join(apps) if apps is not None else "all")
        if action == "upgrade":
            self.printSummary("Manage Foundation install", "included" if manageFoundation else "not required")

        # The optional update RBAC depends on what is installed, so it is worked out and shown before anything is applied
        optionalUpdatePlan = self.planOptionalUpdateRBAC(bundleDir) if action == "update" else []
        if action == "update":
            components = list(dict.fromkeys(optional.component for optional, rendered in optionalUpdatePlan if rendered))
            self.printSummary("RBAC applied for", ", ".join(components) if components else "none")

        statusText = f"Applying RBAC resources for {instanceId}..." if instanceId else "Applying update RBAC resources..."
        successText = f"{action.capitalize()} RBAC is ready for {instanceId}" if instanceId else f"{action.capitalize()} RBAC is ready"

        with Halo(text=statusText, spinner=self.spinner) as h:
            prepareInstallRBAC(
                dynClient=self.dynamicClient,
                namespace=pipelineNamespace,
                instanceId=instanceId or "",
                installRBACDir=bundleDir,
                apps=apps,
                skipMissingNamespaces=(action == "uninstall"),
            )
            self._applySupplementalRBAC(
                action=action,
                instanceId=instanceId or "",
                pipelineNamespace=pipelineNamespace,
                bundleDir=bundleDir,
                aiserviceInstanceId=aiserviceInstanceId,
                manageFoundation=manageFoundation,
                optionalUpdatePlan=optionalUpdatePlan,
            )
            h.stop_and_persist(symbol=self.successIcon, text=successText)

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
