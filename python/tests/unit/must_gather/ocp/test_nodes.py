# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

"""Test OCP node collection."""

from kubernetes.client.rest import ApiException

from mas.cli.must_gather.ocp.nodes import _failureReason


class TestFailureReason:
    """Tests for the explanation written into a node description when pods or events cannot be listed."""

    def test_forbidden_is_explained_without_the_raw_api_error(self):
        """GIVEN a 403 from the API server (minimal RBAC) WHEN explained THEN a short note is returned."""
        error = ApiException(status=403, reason="Forbidden")

        assert _failureReason(error, "pods") == "not permitted to list pods in all namespaces"

    def test_other_api_errors_keep_their_message(self):
        """GIVEN an API error that is not a 403 WHEN explained THEN the original error text is kept."""
        error = ApiException(status=500, reason="Internal Server Error")

        assert _failureReason(error, "events") == str(error)

    def test_other_exceptions_keep_their_message(self):
        """GIVEN an exception that is not an API error WHEN explained THEN the original error text is kept."""
        assert _failureReason(RuntimeError("boom"), "pods") == "boom"
