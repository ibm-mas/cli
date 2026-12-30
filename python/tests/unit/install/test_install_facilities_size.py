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

"""Unit tests for the Facilities `custom` size.

Covers the allowed-size helper, the --facilities-size parser surface, non-interactive
validation (validateFacilitiesSize), the interactive size prompt and agent gating
(facilitiesSettings).
"""

from unittest.mock import MagicMock

import pytest

from mas.cli.install.app import InstallApp
from mas.cli.install.argParser import installArgParser
from mas.cli.install.facilities.agents import facilitiesAgents
from mas.cli.install.facilities.sizes import getAllowedFacilitiesSizes

BASE_SIZES = ["small", "medium", "large"]
CUSTOM_SIZES = ["small", "medium", "large", "custom"]


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("channel", ["9.1.x", "9.1.x-feature", "9.0.x", "", None])
def test_allowed_sizes_before_920(channel):
    """Test that channels before 9.2.0 (or unset) only allow the base sizes.

    GIVEN a Facilities channel before 9.2.0, empty or None
    WHEN getAllowedFacilitiesSizes is called
    THEN small, medium and large are returned
    """
    assert getAllowedFacilitiesSizes(channel) == BASE_SIZES


@pytest.mark.parametrize("channel", ["9.2.x", "9.2.x-feature", "9.3.x"])
def test_allowed_sizes_from_920(channel):
    """Test that channels from 9.2.0 also allow custom.

    GIVEN a Facilities channel 9.2.0 or later (including feature channels)
    WHEN getAllowedFacilitiesSizes is called
    THEN small, medium, large and custom are returned
    """
    assert getAllowedFacilitiesSizes(channel) == CUSTOM_SIZES


def test_allowed_sizes_returns_copy():
    """Test that callers cannot mutate the shared base list.

    GIVEN the list returned for a 9.1 channel
    WHEN the caller mutates it
    THEN a subsequent call is unaffected
    """
    getAllowedFacilitiesSizes("9.1.x").append("x")
    assert getAllowedFacilitiesSizes("9.1.x") == BASE_SIZES


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------


def test_parser_accepts_custom():
    """Test that the parser accepts custom.

    GIVEN --facilities-size custom
    WHEN the install arguments are parsed
    THEN mas_ws_facilities_size is custom
    """
    args = installArgParser.parse_args(["--facilities-size", "custom"])
    assert args.mas_ws_facilities_size == "custom"


def test_parser_rejects_unknown_size():
    """Test that the parser rejects unknown sizes.

    GIVEN --facilities-size huge
    WHEN the install arguments are parsed
    THEN parsing exits with an error
    """
    with pytest.raises(SystemExit):
        installArgParser.parse_args(["--facilities-size", "huge"])


# ---------------------------------------------------------------------------
# Non-interactive validation
# ---------------------------------------------------------------------------


def make_validation_app(channel, size, install=True, **agentModes) -> InstallApp:
    """Build a minimal InstallApp for validateFacilitiesSize."""
    app = InstallApp.__new__(InstallApp)
    app.tuiMode = True
    app.installFacilities = install
    app.params = {"mas_app_channel_facilities": channel, "mas_ws_facilities_size": size}
    for agent, mode in agentModes.items():
        app.params[f"mas_ws_facilities_{agent}_deploymentmode"] = mode
    return app


def test_validate_custom_rejected_before_920():
    """Test that custom is rejected on a 9.1 channel.

    GIVEN Facilities channel 9.1.x and size custom
    WHEN validateFacilitiesSize runs
    THEN a fatal error naming the allowed sizes is raised
    """
    app = make_validation_app("9.1.x", "custom")
    with pytest.raises(RuntimeError, match="small, medium, large"):
        app.validateFacilitiesSize()


def test_validate_custom_accepted_from_920():
    """Test that custom is accepted on 9.2.

    GIVEN Facilities channel 9.2.x and size custom
    WHEN validateFacilitiesSize runs
    THEN no error is raised
    """
    make_validation_app("9.2.x", "custom").validateFacilitiesSize()


@pytest.mark.parametrize("size", BASE_SIZES)
def test_validate_base_sizes_accepted_on_91(size):
    """Test that base sizes are accepted on 9.1 with no agent modes.

    GIVEN Facilities channel 9.1.x, a base size and no agent modes
    WHEN validateFacilitiesSize runs
    THEN no error is raised
    """
    make_validation_app("9.1.x", size).validateFacilitiesSize()


def test_validate_agent_mode_requires_custom():
    """Test that agent modes without custom are rejected.

    GIVEN size small and a wfagent deployment mode
    WHEN validateFacilitiesSize runs
    THEN a fatal error naming --facilities-wfagent-deploymentmode is raised
    """
    app = make_validation_app("9.2.x", "small", wfagent="shared")
    with pytest.raises(RuntimeError, match="--facilities-wfagent-deploymentmode"):
        app.validateFacilitiesSize()


def test_validate_size_check_wins_over_agent_check():
    """Test that the size check is reported first.

    GIVEN channel 9.1.x, size custom and agent modes set
    WHEN validateFacilitiesSize runs
    THEN the size error is raised
    """
    app = make_validation_app("9.1.x", "custom", wfagent="shared")
    with pytest.raises(RuntimeError, match="small, medium, large"):
        app.validateFacilitiesSize()


def test_validate_custom_with_agent_modes():
    """Test that custom with agent modes is accepted.

    GIVEN size custom on 9.2.x and some agent modes
    WHEN validateFacilitiesSize runs
    THEN no error is raised
    """
    make_validation_app("9.2.x", "custom", wfagent="shared", scheduleragent="dedicated").validateFacilitiesSize()


def test_validate_custom_without_agent_modes():
    """Test that custom without agent modes is accepted.

    GIVEN size custom on 9.2.x and no agent modes
    WHEN validateFacilitiesSize runs
    THEN no error is raised
    """
    make_validation_app("9.2.x", "custom").validateFacilitiesSize()


def test_validate_skipped_when_facilities_not_installed():
    """Test that validation is skipped when Facilities is not installed.

    GIVEN installFacilities false, a bad size and agent modes
    WHEN validateFacilitiesSize runs
    THEN no error is raised
    """
    make_validation_app("9.1.x", "custom", install=False, wfagent="shared").validateFacilitiesSize()


# ---------------------------------------------------------------------------
# Interactive prompt
# ---------------------------------------------------------------------------


def run_facilities_settings(channel, advanced, chosenSize):
    """Run facilitiesSettings with mocked prompts and return (app, listPrompts, yesNoPrompts)."""
    app = InstallApp.__new__(InstallApp)
    app.installFacilities = True
    app.showAdvancedOptions = advanced
    app.isInteractiveMode = True
    app._dynClient = MagicMock()
    app.localConfigDir = None
    app.params = {"mas_app_channel_facilities": channel}

    listPrompts = []
    yesNoPrompts = []

    def listSelect(message, options, param=None, default=None):
        listPrompts.append((message, list(options)))
        if param == "mas_ws_facilities_size":
            value = chosenSize
        else:
            value = options[(default or 1) - 1]
        if param:
            app.setParam(param, value)
        return value

    def yesNo(message, *args, **kwargs):
        yesNoPrompts.append(message)
        return False

    for name in ["printH1", "printH2", "printDescription", "selectLocalConfigDir", "generateFacilitiesCfg", "getDefaultStorageClasses", "getStorageClasses"]:
        setattr(app, name, MagicMock())
    app.promptForListSelect = listSelect
    app.yesOrNo = yesNo
    app.promptForInt = MagicMock(return_value=1)
    app.promptForString = MagicMock(return_value="")

    app.facilitiesSettings()
    return app, listPrompts, yesNoPrompts


def sizeOptions(listPrompts):
    """Return the options offered by the size prompt."""
    return next(options for message, options in listPrompts if message == "Select the size:")


def agentPrompts(listPrompts):
    """Return the agent deployment mode prompts."""
    return [message for message, _ in listPrompts if "deployment mode" in message]


def test_interactive_non_advanced_has_no_custom():
    """Test that non-advanced mode never offers custom.

    GIVEN non-advanced mode on channel 9.2.x
    WHEN facilitiesSettings runs
    THEN the size options are small, medium and large
    """
    _, listPrompts, _ = run_facilities_settings("9.2.x", False, "small")
    assert sizeOptions(listPrompts) == BASE_SIZES


def test_interactive_advanced_91_has_no_custom():
    """Test that advanced mode on 9.1 does not offer custom.

    GIVEN advanced mode on channel 9.1.x
    WHEN facilitiesSettings runs
    THEN the size options are small, medium and large
    """
    _, listPrompts, _ = run_facilities_settings("9.1.x", True, "small")
    assert sizeOptions(listPrompts) == BASE_SIZES


def test_interactive_advanced_92_offers_custom():
    """Test that advanced mode on 9.2+ offers custom.

    GIVEN advanced mode on channel 9.2.x
    WHEN facilitiesSettings runs
    THEN custom is among the size options
    """
    _, listPrompts, _ = run_facilities_settings("9.2.x", True, "small")
    assert sizeOptions(listPrompts) == CUSTOM_SIZES


def test_interactive_custom_prompts_each_agent():
    """Test that custom triggers the per-agent prompts without the y/n question.

    GIVEN advanced mode on 9.2.x and size custom
    WHEN facilitiesSettings runs
    THEN every agent is prompted and no flexibility yes/no prompt is asked
    """
    app, listPrompts, yesNoPrompts = run_facilities_settings("9.2.x", True, "custom")
    assert len(agentPrompts(listPrompts)) == len(facilitiesAgents)
    assert "Configure Agents Deployments Flexibility" not in yesNoPrompts
    assert app.getParam("mas_ws_facilities_wfagent_deploymentmode") == "shared"


def test_interactive_non_custom_clears_agents():
    """Test that a non-custom size clears agent modes without prompting.

    GIVEN advanced mode on 9.2.x and size medium
    WHEN facilitiesSettings runs
    THEN no agent prompts occur and all agent modes are empty
    """
    app, listPrompts, _ = run_facilities_settings("9.2.x", True, "medium")
    assert agentPrompts(listPrompts) == []
    for agent in facilitiesAgents:
        assert app.getParam(f"mas_ws_facilities_{agent}_deploymentmode") == ""
