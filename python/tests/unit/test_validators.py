# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/v1.0/legal-v10.html
# *****************************************************************************

"""
Unit tests for the prompt validators (mas.cli.validators).

StorageClassValidator's ``allowNone`` mode is the contract behind the
install flavour's ReadWriteMany prompt, which instructs the user to enter
'none' when the cluster has no suitable class: the validator must accept
that answer without a cluster lookup (there is no storage class actually
named "none"), while the default mode still rejects it.
"""

from unittest.mock import MagicMock, patch

import pytest
from prompt_toolkit.document import Document
from prompt_toolkit.validation import ValidationError

from mas.cli.validators import StorageClassValidator


def _document(text: str) -> Document:
    return Document(text)


class TestStorageClassValidatorAllowNone:
    """Tests for the 'none' exemption on the storage class prompt validator."""

    @pytest.fixture
    def clusterUntouched(self):
        """Patch the cluster interaction so any lookup fails the test loudly."""
        with (
            patch("mas.cli.validators.config.load_kube_config", side_effect=AssertionError("validator touched the cluster")),
            patch("mas.cli.validators.getStorageClass") as mockGet,
        ):
            yield mockGet

    def test_none_is_accepted_without_cluster_lookup(self, clusterUntouched):
        """GIVEN allowNone WHEN 'none' is entered THEN it is accepted without any cluster interaction."""
        StorageClassValidator(allowNone=True).validate(_document("none"))

    def test_none_with_surrounding_whitespace_is_accepted(self, clusterUntouched):
        """GIVEN allowNone WHEN ' none ' is entered THEN it is accepted (the answer is stripped)."""
        StorageClassValidator(allowNone=True).validate(_document("  none  "))

    def test_none_is_rejected_by_default(self):
        """GIVEN the default mode WHEN 'none' is entered THEN it is rejected like any unknown class."""
        with (
            patch("mas.cli.validators.config.load_kube_config"),
            patch("mas.cli.validators.api_client"),
            patch("mas.cli.validators.dynamic"),
            patch("mas.cli.validators.getStorageClass", return_value=None),
        ):
            with pytest.raises(ValidationError) as excinfo:
                StorageClassValidator().validate(_document("none"))

        assert "not available on this cluster" in str(excinfo.value)

    def test_empty_answer_is_rejected_before_any_lookup(self, clusterUntouched):
        """GIVEN either mode WHEN the answer is empty THEN it is rejected without a cluster interaction."""
        with pytest.raises(ValidationError) as excinfo:
            StorageClassValidator(allowNone=True).validate(_document("   "))

        assert "Please enter a storage class name" in str(excinfo.value)

    def test_real_class_still_validated_with_allownone(self):
        """GIVEN allowNone WHEN a real class name is entered THEN the cluster lookup still runs for it."""
        with (
            patch("mas.cli.validators.config.load_kube_config"),
            patch("mas.cli.validators.api_client.ApiClient", return_value=MagicMock()),
            patch("mas.cli.validators.dynamic.DynamicClient", return_value=MagicMock()),
            patch("mas.cli.validators.getStorageClass", return_value=MagicMock()) as mockGet,
        ):
            StorageClassValidator(allowNone=True).validate(_document("fast-rwx"))

        mockGet.assert_called_once()
