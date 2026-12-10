# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/v1.0/legal-v10.html
#
# *****************************************************************************

"""
Unit tests for the TUI-path flag validation (serveTuiMode).

The TUI launches when a command's required parameter (the one thing the
wizard exists to choose) is absent, and only some flags are honored by the
guided workflow: the rest would be silently ignored.  serveTuiMode fails
fast on them instead, listing the offending flags, so a run like
``mas upgrade --next-channel 9.2`` cannot proceed as if the flag had been
picked up.
"""

import pytest

from mas.cli.tui.shell import _unsupportedTuiFlags, serveTuiMode
from mas.cli.update.app import UpdateApp
from mas.cli.update.argParser import updateArgParser
from mas.cli.upgrade.app import UpgradeApp
from mas.cli.upgrade.argParser import upgradeArgParser


class TestUnsupportedTuiFlags:
    """Tests for the flag classification itself."""

    def test_upgrade_next_channel_is_not_honored(self):
        """GIVEN the upgrade TUI path WHEN --next-channel is set THEN it is reported as unsupported (the wizard's target-channel step chooses the target)."""
        app = UpgradeApp()
        args = upgradeArgParser.parse_args(["--next-channel", "9.2.x"])
        assert _unsupportedTuiFlags(app, upgradeArgParser, args) == ["--next-channel"]

    def test_upgrade_no_confirm_and_slack_are_not_honored(self):
        """GIVEN the upgrade TUI path WHEN --no-confirm / slack flags are set THEN they are reported: the wizard always confirms via its review screen and only the non-interactive preamble applies slack."""
        app = UpgradeApp()
        args = upgradeArgParser.parse_args(["--no-confirm", "--slack-token", "x", "--slack-channel", "c"])
        assert _unsupportedTuiFlags(app, upgradeArgParser, args) == ["--no-confirm", "--slack-token", "--slack-channel"]

    def test_upgrade_supported_flags_are_allowed(self):
        """GIVEN the upgrade TUI path WHEN the flags the wizard honors are set THEN nothing is reported."""
        app = UpgradeApp()
        args = upgradeArgParser.parse_args(
            [
                "--image-pull-policy",
                "Always",
                "--skip-pre-check",
                "--storage-class-rwo",
                "fast-rwo",
                "--olm-approval-timeout",
                "300",
                "--service-account",
                "my-sa",
            ]
        )
        assert _unsupportedTuiFlags(app, upgradeArgParser, args) == []

    def test_update_no_confirm_is_not_honored(self):
        """GIVEN the update TUI path WHEN --no-confirm is set THEN it is reported (the wizard always confirms via its review screen)."""
        app = UpdateApp()
        args = updateArgParser.parse_args(["--no-confirm"])
        assert _unsupportedTuiFlags(app, updateArgParser, args) == ["--no-confirm"]

    def test_update_flags_are_allowed(self):
        """GIVEN the update TUI path WHEN passthrough flags are set THEN nothing is reported (the update wizard honors every flag except --no-confirm)."""
        app = UpdateApp()
        args = updateArgParser.parse_args(["--image-pull-policy", "Always", "--skip-pre-check"])
        assert _unsupportedTuiFlags(app, updateArgParser, args) == []

    def test_apps_without_the_attribute_allow_everything(self):
        """GIVEN an app that does not define TUI_SUPPORTED_ARGS WHEN any flag is set THEN nothing is reported (the check is opt-in per command)."""
        from unittest.mock import MagicMock

        app = MagicMock(spec=[])  # no TUI_SUPPORTED_ARGS attribute
        args = upgradeArgParser.parse_args(["--next-channel", "9.2.x"])
        assert _unsupportedTuiFlags(app, upgradeArgParser, args) == []


class TestServeTuiModeValidation:
    """Tests for the serveTuiMode exit on unsupported flags."""

    def test_upgrade_tui_exits_on_next_channel(self):
        """GIVEN mas upgrade with --next-channel but no --mas-instance-id WHEN the TUI is served THEN the process exits with a clear error naming the flag."""
        with pytest.raises(SystemExit) as excinfo:
            serveTuiMode("upgrade", ["--next-channel", "9.2.x"])

        # sys.exit(message) carries the message as the exit code
        message = str(excinfo.value.code)
        assert "--next-channel" in message
        assert "cannot be used in interactive mode" in message

    def test_upgrade_tui_accepts_supported_flags(self):
        """GIVEN mas upgrade with only wizard-honored flags and no --mas-instance-id WHEN the TUI is served THEN the validation passes (the Textual app starts; the test stops it)."""
        from mas.cli.tui.shell import TextualShell

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(TextualShell, "run", lambda self: None)
            # Must not raise: validation passes and the (stubbed) app runs
            serveTuiMode("upgrade", ["--image-pull-policy", "Always"])
