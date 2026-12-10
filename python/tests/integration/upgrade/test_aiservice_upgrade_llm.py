#!/usr/bin/env python
# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/licenses/v10.html
#
# *****************************************************************************

import pytest
from unittest.mock import Mock, patch
from prompt_toolkit.application import create_app_session
from prompt_toolkit.output import DummyOutput

from mas.cli.aiservice.upgrade.app import AiServiceUpgradeApp
from mas.cli.aiservice.upgrade.argParser import upgradeArgParser

BASE_ARGS = ["--aiservice-instance-id", "inst1", "--no-confirm", "--accept-license"]


@pytest.fixture
def upgrade_app():
    with create_app_session(output=DummyOutput()):
        app = AiServiceUpgradeApp()
        app._dynClient = Mock()
        app.params = {}
        yield app


def _run(app, argv, current_channel="9.2.x"):
    """Run the AI Service upgrade flow to the PipelineRun submission and return the launch mock."""
    with (
        patch("mas.cli.aiservice.upgrade.app.getAiserviceChannel", return_value=current_channel),
        patch("mas.cli.aiservice.upgrade.app.launchAiServiceUpgradePipeline", return_value="https://example.com/pipelinerun") as mock_launch,
        patch("mas.cli.aiservice.upgrade.app.installOpenShiftPipelines", return_value=True),
        patch("mas.cli.aiservice.upgrade.app.updateTektonDefinitions"),
        patch("mas.cli.aiservice.upgrade.app.createNamespace"),
        patch.object(AiServiceUpgradeApp, "lookupTargetArchitecture"),
        patch.object(AiServiceUpgradeApp, "createTektonFileWithDigest"),
    ):
        app.upgrade(argv)
    return mock_launch


def test_help_lists_llm_options():
    helpText = upgradeArgParser.format_help()
    for flag in ["--llm-provider", "--llm-api-format", "--watsonxai-url", "--llm-model-id", "--llm-client-id", "--llm-client-secret", "--llm-refresh-token"]:
        assert flag in helpText


def test_upgrade_without_llm_options_sends_no_llm_params(upgrade_app):
    mock_launch = _run(upgrade_app, BASE_ARGS)
    params = mock_launch.call_args[1]["params"]
    assert params["aiservice_channel"] == "9.3.x-feature"
    assert [name for name in params if name.startswith("aiservice_llm_")] == []
    assert "aiservice_watsonxai_url" not in params


def test_upgrade_sends_provider_url(upgrade_app):
    mock_launch = _run(upgrade_app, BASE_ARGS + ["--llm-provider", "geap", "--watsonxai-url", "https://geap.example.com"])
    assert mock_launch.call_args[1]["params"]["aiservice_watsonxai_url"] == "https://geap.example.com"


def test_upgrade_url_requires_provider(upgrade_app):
    with pytest.raises(SystemExit):
        _run(upgrade_app, BASE_ARGS + ["--watsonxai-url", "https://geap.example.com"])


def test_upgrade_9_2_to_9_3_with_geap(upgrade_app):
    mock_launch = _run(upgrade_app, BASE_ARGS + ["--llm-provider", "geap", "--llm-api-format", "openai"])
    params = mock_launch.call_args[1]["params"]
    assert params["aiservice_instance_id"] == "inst1"
    assert params["aiservice_channel"] == "9.3.x-feature"
    assert params["aiservice_llm_provider"] == "geap"
    assert params["aiservice_llm_api_format"] == "openai"
    assert "aiservice_llm_client_id" not in params


def test_upgrade_with_full_llm_settings(upgrade_app):
    mock_launch = _run(
        upgrade_app,
        BASE_ARGS
        + [
            "--llm-provider",
            "geap",
            "--llm-api-format",
            "openai",
            "--llm-model-id",
            "model1",
            "--llm-client-id",
            "id1",
            "--llm-client-secret",
            "secret1",
            "--llm-refresh-token",
            "token1",
        ],
    )
    params = mock_launch.call_args[1]["params"]
    assert params["aiservice_llm_model_id"] == "model1"
    assert params["aiservice_llm_client_id"] == "id1"
    assert params["aiservice_llm_client_secret"] == "secret1"
    assert params["aiservice_llm_refresh_token"] == "token1"


def test_upgrade_oauth_values_must_come_together(upgrade_app):
    with pytest.raises(SystemExit):
        _run(upgrade_app, BASE_ARGS + ["--llm-provider", "geap", "--llm-client-id", "id1"])


def test_upgrade_llm_options_require_provider(upgrade_app):
    with pytest.raises(SystemExit):
        _run(upgrade_app, BASE_ARGS + ["--llm-api-format", "openai"])


def test_upgrade_secrets_are_not_printed(upgrade_app, capsys):
    _run(
        upgrade_app,
        BASE_ARGS + ["--llm-provider", "geap", "--llm-client-id", "id1", "--llm-client-secret", "topsecret", "--llm-refresh-token", "toptoken"],
    )
    output = capsys.readouterr().out
    assert "topsecret" not in output
    assert "toptoken" not in output
