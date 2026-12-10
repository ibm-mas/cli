# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
# *****************************************************************************

"""Workflow definition for the MAS upgrade command.

Builds the ordered list of WorkflowStep objects that the Textual TUI
shell renders when the user runs ``mas-cli upgrade`` without arguments.
"""

from typing import Any

from mas.cli.tui.models import WorkflowDefinition, WorkflowField, WorkflowStep, WorkflowSummaryItem
from mas.cli.tui.screens import LaunchScreen, LicenseAcceptanceScreen, ReviewScreen
from mas.cli.common.workflow import connectClusterStep, storageClassStep


def _nonInteractiveCommand(appInstance: Any) -> str:
    """Render the equivalent non-interactive ``mas upgrade`` command.

    Delegates to ``UpgradeApp.buildCommand()`` (the ``upgradeArgBuilderMixin``
    from PR #2713, round-trip tested in
    ``tests/unit/upgrade/test_upgrade_arg_builder.py``) so the TUI shows exactly
    what the classic interactive wizard would print.

    Args:
        appInstance (Any): An ``UpgradeApp`` instance with populated params.

    Returns:
        str: The rendered command, secrets masked as environment variables.
    """
    return appInstance.buildCommand()


def _scriptFilename(appInstance: Any) -> str:
    """Default filename for the review screen's Save Script button.

    Mirrors the filename offered by the classic interactive flow
    (the ``offerCommandScript`` call in ``UpgradeApp.upgrade()``).

    Args:
        appInstance (Any): An ``UpgradeApp`` instance.

    Returns:
        str: e.g. ``mas-upgrade-inst1.sh``.
    """
    return f"mas-upgrade-{appInstance.params.get('mas_instance_id', 'instance')}.sh"


def _serviceAccountReview(appInstance: Any) -> list:
    """Build the review section describing the pipeline service account.

    Explains what ``--service-account`` is for and what happens with and
    without it, because the guided workflow has no step for it: it can only
    be supplied on the command line when launching the wizard.

    Args:
        appInstance (Any): An ``UpgradeApp`` instance with populated params.

    Returns:
        list: Markdown lines for the service account section.
    """
    serviceAccount = appInstance.params.get("service_account_name")
    lines = ["## Pipeline Service Account", ""]
    if serviceAccount:
        lines += [
            f"**Service Account:** {serviceAccount}  ",
            "",
            f"The upgrade pipeline will run as the custom service account '{serviceAccount}'. The default 'pipeline' service account will not be bound to "
            "cluster-admin, so the upgrade is limited to the permissions granted to this service account. It must already exist in the pipelines namespace "
            "(create it with `mas setup-rbac --upgrade`); the CLI does not check this.",
            "",
        ]
    else:
        lines += [
            "**Service Account:** pipeline (default)  ",
            "",
            "The upgrade pipeline will run as the default 'pipeline' service account, which the CLI binds to cluster-admin. To run the upgrade with minimal "
            "RBAC instead, run `mas setup-rbac --upgrade` and start this command again with `--service-account <name>`.",
            "",
        ]
    return lines


def buildUpgradeReview(appInstance: Any) -> str:
    """Build the Markdown review text for the upgrade command.

    Mirrors the ``printH1``/``printSummary`` calls in the review settings
    section of ``UpgradeApp.upgrade()`` so the TUI review screen looks like
    its CLI counterpart.

    Args:
        appInstance (Any): An ``UpgradeApp`` instance with ``currentChannel``,
            ``nextChannel`` and the pipeline storage class attributes
            populated (by ``prepareUpgrade``).

    Returns:
        str: Markdown document string ready for the Textual Markdown widget.
    """

    def _row(label: str, value) -> str:
        rendered = "—" if value in (None, "") else str(value)
        return f"**{label}:** {rendered}  "

    lines = [
        "## Upgrade Summary",
        "",
        _row("Instance ID", appInstance.params.get("mas_instance_id")),
        _row("Current MAS Channel", getattr(appInstance, "currentChannel", None)),
        _row("Next MAS Channel", getattr(appInstance, "nextChannel", None)),
        _row("Skip Pre-Upgrade Checks", getattr(appInstance, "skipPreCheck", None)),
        "",
    ]

    # Only present when the manage-foundation step configured an installation
    if appInstance.params.get("should_install_manage_foundation") == "true":
        lines += [
            "## Manage Foundation",
            "",
            _row("Installation", "Will be installed during this upgrade"),
            _row("Db2 Storage Class (RWO)", appInstance.params.get("storage_class_rwo")),
            _row("Db2 Storage Class (RWX)", appInstance.params.get("storage_class_rwx")),
            "",
        ]

    lines += [
        "## Pipeline Storage",
        "",
        _row("Storage Class", getattr(appInstance, "pipelineStorageClass", None)),
        _row("Access Mode", getattr(appInstance, "pipelineStorageAccessMode", None)),
        "",
    ]
    lines += _serviceAccountReview(appInstance)
    lines += [
        "## OLM Install Plan Approval",
        "",
        _row("Approval Mode", appInstance.olmApprovalSummary()),
        "",
    ]
    return "\n".join(lines)


def buildUpgradeWorkflow(appInstance: Any) -> WorkflowDefinition:
    """Build the workflow definition for the upgrade command.

    Constructs the ordered list of steps shown in the TUI when the user
    invokes ``mas-cli upgrade`` without arguments.

    The seven steps are:

    1. **connect-cluster** — Collect OCP credentials and connect, then fetch
       the list of installed MAS instance IDs via ``post_connect``.  If no
       instances are found the error is shown on the connect screen.
    2. **instance-selection** — Select which MAS instance to upgrade.  On
       Next, ``prepareUpgradeForInstanceSelection`` runs as the validator:
       it clears any previously chosen target channel, then detects the
       current and next channels, validates app compatibility, evaluates
       RBAC and resolves the pipeline storage class — the same logic as
       the non-interactive path.  Errors are shown inline.
    3. **target-channel** — Choose the release to upgrade to: the
       auto-detected target (pre-selected) or the current channel, which
       re-runs this release's upgrade — the supported way to complete an
       upgrade that failed part-way (e.g. MAS core reached 9.1.x but the
       Manage Foundation install never happened).  The upgrade pipeline
       is idempotent, so a re-run is always safe.  On Next,
       ``prepareUpgrade`` re-runs with the chosen target.
    4. **license-acceptance** — Conditional step shown only when the target
       channel resolved by ``prepareUpgrade`` carries a license that has not
       been accepted yet (``licenseAcceptancePending``): the TUI equivalent
       of the classic wizard's license prompt and of ``--accept-license``.
    5. **manage-foundation** — Conditional step shown only when the upgrade
       needs to install Manage Foundation (9.0.x to 9.1.x without Manage,
       ``manageFoundationPending``): collects the Db2 storage classes via
       the shared storage class step — dropdowns of the cluster's storage
       classes with the detected provider's classes pre-selected (blank =
       auto-detect) — and runs the same configuration as the classic
       wizard's Manage Foundation block.  The IBM entitlement key is read
       back from the cluster's ``ibm-entitlement`` secret — it is not an
       input; a missing key is a fatal error.
    6. **review** — Review all settings before proceeding, including the
       equivalent non-interactive ``mas upgrade`` command (with copy /
       save-as-script).  The Confirm button advances to the launch step.
    7. **launch** — Submits the Tekton upgrade pipeline, then re-displays
       the non-interactive command for reference.  The Done button exits
       the app.

    Args:
        appInstance (Any): An ``UpgradeApp`` instance whose methods are used
            as step actions and validators.

    Returns:
        WorkflowDefinition: Ordered list of WorkflowStep objects.
    """
    connectStep = connectClusterStep(appInstance, post_connect=appInstance.fetchInstalledInstanceIds)

    instanceSelectionStep = WorkflowStep(
        id="instance-selection",
        heading="Select MAS Instance",
        heading_level="h1",
        description=[
            "Select the MAS instance to upgrade to the next available release.",
        ],
        fields=[
            WorkflowField(
                id="mas_instance_id",
                label="MAS Instance ID",
                type="select",
                required=True,
                options=lambda: appInstance._installedInstanceIds,
            ),
        ],
        # The wrapper clears any target channel chosen on the target-channel
        # step before re-deriving it for the newly selected instance
        validator=appInstance.prepareUpgradeForInstanceSelection,
        # Shown next to the busy spinner while prepareUpgrade runs — it
        # makes blocking cluster calls (channel detection, compatibility
        # checks, RBAC evaluation, pipeline storage class resolution) that
        # can take a while.
        validator_status="Preparing upgrade…",
    )

    # Choose the release to upgrade to.  Only shown when prepareUpgrade
    # detected the instance's current channel (the field options and the
    # pre-selected default — the auto-derived target — are read from the
    # validator's state, so they compose after instance-selection
    # completes).  Selecting the current channel re-runs that release's
    # upgrade: an explicit target is a complete override that is never
    # short-circuited with "No action required" — the pipeline is
    # idempotent, so this is the supported way to complete an upgrade that
    # failed part-way (e.g. core reached 9.1.x but the Manage Foundation
    # install never happened).  The validator re-runs prepareUpgrade, which
    # picks the choice up from the upgrade_target_channel param the field
    # writes, re-validating compatibility and the manage-foundation /
    # license conditions against the chosen target.
    targetChannelStep = WorkflowStep(
        id="target-channel",
        heading="Select Target Channel",
        heading_level="h1",
        description=[
            "Choose the release to upgrade to. The target detected from the current installation is pre-selected.",
            "Selecting the current channel re-runs this release's upgrade: the pipeline is idempotent, so this is safe, and it is how you complete an upgrade that failed part-way (for example, when MAS core was upgraded but an application or the Manage Foundation install was not).",
        ],
        fields=[
            WorkflowField(
                id="upgrade_target_channel",
                label="Target MAS Channel",
                type="select",
                required=True,
                options=lambda: appInstance.targetChannelOptions(),
                default=lambda: appInstance.autoNextChannel,
            ),
        ],
        validator=appInstance.prepareUpgrade,
        validator_status="Validating target channel…",
        condition=lambda p: appInstance.currentChannel not in (None, "", "Unknown"),
    )

    # Only shown when prepareUpgrade resolved a target channel carrying a
    # license that has not been accepted yet.  The condition closes over the
    # app instance so it reads the validator's state (nextChannel /
    # licenseAccepted) rather than the params dict; the shell re-evaluates it
    # after the instance-selection step completes, so the panel composes (and
    # the license text resolves) with the selected instance's target channel.
    licenseAcceptanceStep = WorkflowStep(
        id="license-acceptance",
        heading="License Terms",
        heading_level="h1",
        # The {channel} placeholder is filled in by the screen with the
        # target channel resolved by prepareUpgrade, so the description
        # names the release whose license links follow it directly.
        description=[
            "To continue with the upgrade, you must accept the license terms for MAS {channel}:",
        ],
        screen_class=LicenseAcceptanceScreen,
        condition=lambda p: appInstance.licenseAcceptancePending(),
    )

    # Only shown when prepareUpgrade detected that this upgrade needs to
    # install Manage Foundation (9.0.x to 9.1.x without Manage).  Built by
    # the shared storageClassStep (mas/cli/common/workflow.py): the storage
    # class fields are dropdowns populated from the cluster in a worker
    # thread, with the auto-detected provider's classes pre-selected and
    # the provider shown in a context row.  They are optional — leaving
    # them blank uses the classes auto-detected by the validator.  The IBM
    # entitlement key is not collected here — prepareManageFoundation
    # reads it from the cluster's ibm-entitlement secret and fails fatally
    # when it is missing.  The condition closes over the app instance so
    # it reads the validator's state; once the step completes,
    # should_install_manage_foundation is set and it is skipped on
    # re-navigation.
    manageFoundationStep = storageClassStep(
        appInstance,
        id="manage-foundation",
        heading="Configure Manage Foundation",
        description=[
            "Upgrading to MAS 9.1.x will install Manage Foundation: the User, Security groups, Application configurator and Mobile configurator capabilities.",
            "Select the storage classes for the Manage Foundation Db2 instances from the cluster's available classes — the detected storage provider's classes are pre-selected. Leave them blank to use the storage classes auto-detected from the cluster.",
        ],
        validator=appInstance.prepareManageFoundation,
        validator_status="Configuring Manage Foundation…",
        condition=lambda p: appInstance.manageFoundationPending(),
    )

    reviewStep = WorkflowStep(
        id="review",
        heading="Review Settings",
        heading_level="h1",
        description=["Please carefully review your choices below."],
        screen_class=ReviewScreen,
        screen_kwargs={
            "review_builder": buildUpgradeReview,
            "command_builder": _nonInteractiveCommand,
            "script_filename_builder": _scriptFilename,
        },
        summary=[
            WorkflowSummaryItem(label="MAS Instance ID", param="mas_instance_id"),
            WorkflowSummaryItem(label="Current MAS Channel", attr="currentChannel"),
            WorkflowSummaryItem(label="Next MAS Channel", attr="nextChannel"),
            WorkflowSummaryItem(label="Skip Pre-Upgrade Checks", attr="skipPreCheck"),
            WorkflowSummaryItem(label="Pipeline Storage Class", attr="pipelineStorageClass"),
            WorkflowSummaryItem(label="Pipeline Storage Access Mode", attr="pipelineStorageAccessMode"),
            WorkflowSummaryItem(label="Service Account", param="service_account_name"),
        ],
    )

    launchStep = WorkflowStep(
        id="launch",
        heading="Launch Upgrade",
        heading_level="h1",
        description=["Submitting the Tekton pipeline for MAS upgrade."],
        screen_class=LaunchScreen,
        screen_kwargs={
            "command_builder": _nonInteractiveCommand,
            "launch_method": "launchUpgrade",
        },
    )

    return [
        connectStep,
        instanceSelectionStep,
        targetChannelStep,
        licenseAcceptanceStep,
        manageFoundationStep,
        reviewStep,
        launchStep,
    ]
