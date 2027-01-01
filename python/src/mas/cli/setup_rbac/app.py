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
from mas.devops.mas import getInstalledApps, getMasChannel
from mas.devops.ocp import getStorageClasses
from mas.devops.tekton import prepareInstallRBAC

logger = logging.getLogger(__name__)

AISERVICE_INSTANCE_ID_PATTERN = re.compile(r"[a-z]([a-z0-9-]{1,10})[a-z0-9]")
NAMESPACE_PATTERN = re.compile(r"[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?")


class SetupRBACApp(BaseApp):
    def _validateArgs(self) -> None:
        """Validate the parsed arguments that argparse cannot check on its own."""
        aiserviceInstanceId = self.args.aiservice_instance_id
        if aiserviceInstanceId and not AISERVICE_INSTANCE_ID_PATTERN.fullmatch(aiserviceInstanceId):
            self.fatalError(
                "Invalid AI Service instance ID: must be 3-12 characters, lowercase letters, numbers and hyphens, starting with a letter and ending with a letter or number"
            )

        if self.args.action != "must-gather" and (self.args.include_dependencies or self.args.extra_namespaces):
            self.fatalError("--include-dependencies and --extra-namespaces can only be used with --action must-gather")

        for namespace in self._extraNamespaces():
            if not NAMESPACE_PATTERN.fullmatch(namespace):
                self.fatalError(f"Invalid namespace in --extra-namespaces: '{namespace}'")

    def _extraNamespaces(self) -> list[str]:
        """Return the namespaces given with --extra-namespaces, without blanks and duplicates."""
        namespaces = [namespace.strip() for namespace in (self.args.extra_namespaces or "").split(",")]
        return list(dict.fromkeys(namespace for namespace in namespaces if namespace))

    def _resolveTargetApps(self, action: str, instanceId: str) -> list[str] | None:
        """
        Determine the list of applications to scope RBAC resources for.

        For new installations ('install'), returns None so all application RBAC resources are created.
        For 'uninstall', also returns None: the uninstall pipeline always works through every application, so RBAC is created
        for all of them.
        For 'must-gather', also returns None: it collects every application namespace that exists, including those of applications that
        are not reported as installed, and the namespaces that do not exist are skipped.
        For commands operating on existing instances ('upgrade', 'update', etc.), queries the cluster
        for installed applications to only apply RBAC for active namespaces.
        """
        if action in ("install", "uninstall", "must-gather"):
            return None
        return getInstalledApps(self.dynamicClient, instanceId)

    def _requiresManageFoundation(self, action: str, instanceId: str, apps: list[str] | None) -> bool:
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

    def _requiresDb2NoRootSquash(self, action: str, manageFoundation: bool) -> bool:
        """
        Check if the Db2 norootsquash RBAC is required.

        The db2 role only sets up norootsquash when Db2 uses IBM Cloud File storage (ibmc-file or ibmc-vpc-file storage classes,
        so only on ROKS), and the only upgrade that installs Db2 is the Manage Foundation install.
        """
        if action != "upgrade" or not manageFoundation:
            return False
        return any("ibmc-file" in sc.metadata.name or "ibmc-vpc-file" in sc.metadata.name for sc in getStorageClasses(self.dynamicClient))

    def applyDb2NoRootSquashRBAC(self, pipelineNamespace: str, instanceId: str, bundleDir: str) -> None:
        """Apply supplemental Db2 norootsquash RBAC bundle, needed on ROKS clusters with IBM Cloud File storage."""
        db2NoRootSquashDir = path.join(bundleDir, "db2-norootsquash")
        if path.isdir(db2NoRootSquashDir):
            prepareInstallRBAC(
                dynClient=self.dynamicClient,
                namespace=pipelineNamespace,
                instanceId=instanceId,
                installRBACDir=db2NoRootSquashDir,
            )

    def applyAIServiceRBAC(self, pipelineNamespace: str, instanceId: str, aiserviceInstanceId: str, rbacDir: str, action: str = "install") -> None:
        """
        Apply the optional AI Service RBAC: pipeline/aiservice.yaml when AI Service is configured with 'mas install',
        or user/aiservice.yaml when AI Service is collected by 'mas must-gather'.
        The file is not part of the standard kustomization. It needs the AI Service instance ID, which prepareInstallRBAC
        does not accept, so the ID is substituted into a temporary single-file bundle.
        """
        aiserviceManifest = path.join(rbacDir, "user" if action == "must-gather" else "pipeline", "aiservice.yaml")
        if not path.isfile(aiserviceManifest):
            logger.warning(f"AI Service RBAC manifest not found at {aiserviceManifest}, skipping")
            return

        with open(aiserviceManifest, "r") as f:
            content = f.read().replace("{{ aiservice_instance_id }}", aiserviceInstanceId)
        self._applyManifest(content, pipelineNamespace, instanceId, skipMissingNamespaces=(action == "must-gather"))

    def _applyManifest(self, content: str, pipelineNamespace: str, instanceId: str, skipMissingNamespaces: bool = False) -> None:
        """
        Apply manifests that are not part of the standard kustomization. prepareInstallRBAC only reads a bundle from a directory,
        so the content is written into a temporary single-file bundle.
        """
        with tempfile.TemporaryDirectory() as tmpDir:
            with open(path.join(tmpDir, "manifest.yaml"), "w") as f:
                f.write(content)
            with open(path.join(tmpDir, "kustomization.yaml"), "w") as f:
                f.write("resources:\n  - manifest.yaml\n")
            prepareInstallRBAC(
                dynClient=self.dynamicClient,
                namespace=pipelineNamespace,
                instanceId=instanceId,
                installRBACDir=tmpDir,
                skipMissingNamespaces=skipMissingNamespaces,
            )

    def applyDependenciesRBAC(self, pipelineNamespace: str, instanceId: str, rbacDir: str) -> None:
        """Apply user/dependencies.yaml, the must-gather RBAC for the default namespaces of the dependencies."""
        dependenciesManifest = path.join(rbacDir, "user", "dependencies.yaml")
        if not path.isfile(dependenciesManifest):
            logger.warning(f"Dependencies RBAC manifest not found at {dependenciesManifest}, skipping")
            return

        with open(dependenciesManifest, "r") as f:
            self._applyManifest(f.read(), pipelineNamespace, instanceId, skipMissingNamespaces=True)

    def applyExtraNamespacesRBAC(self, pipelineNamespace: str, instanceId: str, rbacDir: str, namespaces: list[str]) -> None:
        """Apply user/extra-namespace.yaml, the must-gather RBAC for each of the namespaces given with --extra-namespaces."""
        extraNamespaceManifest = path.join(rbacDir, "user", "extra-namespace.yaml")
        if not path.isfile(extraNamespaceManifest):
            logger.warning(f"Extra namespace RBAC manifest not found at {extraNamespaceManifest}, skipping")
            return

        with open(extraNamespaceManifest, "r") as f:
            template = f.read()
        content = "\n".join(template.replace("{{ extra_namespace }}", namespace) for namespace in namespaces)
        self._applyManifest(content, pipelineNamespace, instanceId, skipMissingNamespaces=True)

    def _applySupplementalRBAC(
        self,
        action: str,
        instanceId: str,
        pipelineNamespace: str,
        bundleDir: str,
        aiserviceInstanceId: str | None,
        manageFoundation: bool,
        includeDependencies: bool = False,
        extraNamespaces: list[str] | None = None,
        db2NoRootSquash: bool = False,
    ) -> None:
        """Apply any action-specific supplemental RBAC bundles."""
        if action == "upgrade" and manageFoundation:
            self.applyManageFoundationRBAC(pipelineNamespace, instanceId, bundleDir)

        if action == "upgrade" and db2NoRootSquash:
            self.applyDb2NoRootSquashRBAC(pipelineNamespace, instanceId, bundleDir)

        if action in ("install", "must-gather") and aiserviceInstanceId:
            self.applyAIServiceRBAC(pipelineNamespace, instanceId, aiserviceInstanceId, bundleDir, action)

        if action == "must-gather" and includeDependencies:
            self.applyDependenciesRBAC(pipelineNamespace, instanceId, bundleDir)

        if action == "must-gather" and extraNamespaces:
            self.applyExtraNamespacesRBAC(pipelineNamespace, instanceId, bundleDir, extraNamespaces)

    def _printSummary(
        self,
        action: str,
        instanceId: str,
        aiserviceInstanceId: str | None,
        pipelineNamespace: str,
        userSA: str,
        pipelineSA: str,
        apps: list[str] | None,
        manageFoundation: bool,
        includeDependencies: bool = False,
        extraNamespaces: list[str] | None = None,
        db2NoRootSquash: bool = False,
    ) -> None:
        """Print what is about to be applied."""
        self.printH1(f"Create RBAC resources for MAS {action}")
        # must-gather only runs as the user, it has no pipeline and so no pipeline service account
        if action == "must-gather":
            serviceAccounts = f"the fine-grained service account used to run 'mas {action}'"
        else:
            serviceAccounts = f"the fine-grained service accounts used to run 'mas {action}' and the {action} pipeline"
        self.printDescription(
            [
                f"This will apply the minimal {action} RBAC bundle for the target MAS instance.",
                f"The bundle creates {serviceAccounts}.",
            ]
        )
        self.printSummary("Action", action)
        self.printSummary("Instance ID", instanceId)
        if aiserviceInstanceId:
            self.printSummary("AI Service Instance ID", aiserviceInstanceId)
        self.printSummary("Pipeline Namespace", pipelineNamespace)
        self.printSummary("User Service Account", userSA)
        if action != "must-gather":
            self.printSummary("Pipeline Service Account", pipelineSA)
        self.printSummary("Applications", ",".join(apps) if apps is not None else "all")
        if action == "upgrade":
            self.printSummary("Manage Foundation install", "included" if manageFoundation else "not required")
            self.printSummary("Db2 norootsquash (IBM Cloud File storage)", "included" if db2NoRootSquash else "not required")
        if action == "must-gather":
            self.printSummary("Dependency namespaces", "included" if includeDependencies else "not included")
            if extraNamespaces:
                self.printSummary("Extra namespaces", ",".join(extraNamespaces))

    def _printNextSteps(self, action: str, instanceId: str, pipelineNamespace: str, userSA: str, pipelineSA: str, tokenSecret: str) -> None:
        """Print how to use the service accounts created by this command."""
        if action == "must-gather":
            description = (
                f"The RBAC resources for {action} have been created. "
                f"Use the service account created by this command to run 'mas must-gather' without relying on cluster-admin permissions."
            )
            runStep = f"2. Run 'mas must-gather' (e.g. 'mas must-gather --mas-instance-ids {instanceId}')"
        else:
            description = (
                f"The RBAC resources for the {action} pipeline have been created. "
                f"Use the service accounts created by this command to run MAS {action} without relying on cluster-admin permissions."
            )
            runStep = (
                f"2. Run 'mas {action}' with the '--service-account {pipelineSA}' flag to use the '{pipelineSA}' service account for the {action} pipeline"
            )

        self.printH1("Next Steps")
        self.printDescription([description])
        self.printHighlight(
            [
                f"1. Log in using the token in secret '{tokenSecret}' (namespace '{pipelineNamespace}') of the '{userSA}' service account",
                runStep,
            ]
        )

    def setupRBAC(self, argv):
        """
        Create the minimal RBAC resources for any MAS command (--action install, upgrade, update, etc.).
        This is intended to be used in cases where the user does not have permissions to create RBAC resources in the cluster.
        The cluster admin creates the necessary RBAC resources for them before they run the command.
        """
        self.args = setupRBACArgParser.parse_args(args=argv)
        self.noConfirm = self.args.no_confirm
        self._validateArgs()

        action = self.args.action
        instanceId = self.args.mas_instance_id
        aiserviceInstanceId = self.args.aiservice_instance_id
        pipelineNamespace = f"mas-{instanceId}-pipelines"

        bundleDir = self._findRBACDir(action)
        if not path.isfile(path.join(bundleDir, "kustomization.yaml")):
            self.fatalError(f"Could not find RBAC bundle for action '{action}' at '{bundleDir}'")

        # The bundles follow one naming pattern, so the names can be derived from the action:
        # mas-<id>-<action>-user, mas-<id>-<action>-pipeline and mas-<id>-<action>-token
        userSA = f"mas-{instanceId}-{action}-user"
        pipelineSA = f"mas-{instanceId}-{action}-pipeline"
        tokenSecret = f"mas-{instanceId}-{action}-token"

        self.printH1("Set Target OpenShift Cluster")
        self.connect()

        apps = self._resolveTargetApps(action, instanceId)
        manageFoundation = self._requiresManageFoundation(action, instanceId, apps)
        db2NoRootSquash = self._requiresDb2NoRootSquash(action, manageFoundation)

        includeDependencies = self.args.include_dependencies
        extraNamespaces = self._extraNamespaces()

        self._printSummary(
            action,
            instanceId,
            aiserviceInstanceId,
            pipelineNamespace,
            userSA,
            pipelineSA,
            apps,
            manageFoundation,
            includeDependencies,
            extraNamespaces,
            db2NoRootSquash,
        )

        with Halo(text=f"Applying RBAC resources for {instanceId}...", spinner=self.spinner) as h:
            prepareInstallRBAC(
                dynClient=self.dynamicClient,
                namespace=pipelineNamespace,
                instanceId=instanceId,
                installRBACDir=bundleDir,
                apps=apps,
                skipMissingNamespaces=(action in ("uninstall", "must-gather")),
            )
            self._applySupplementalRBAC(
                action=action,
                instanceId=instanceId,
                pipelineNamespace=pipelineNamespace,
                bundleDir=bundleDir,
                aiserviceInstanceId=aiserviceInstanceId,
                manageFoundation=manageFoundation,
                includeDependencies=includeDependencies,
                extraNamespaces=extraNamespaces,
                db2NoRootSquash=db2NoRootSquash,
            )
            h.stop_and_persist(symbol=self.successIcon, text=f"{action.capitalize()} RBAC is ready for {instanceId}")

        self._printNextSteps(action, instanceId, pipelineNamespace, userSA, pipelineSA, tokenSecret)
