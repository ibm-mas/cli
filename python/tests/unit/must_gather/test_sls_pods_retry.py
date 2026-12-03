# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

"""Tests for SLS namespace filtering and pod log read retries."""

from unittest.mock import Mock, patch
import pytest
from kubernetes.client.exceptions import ApiException

from mas.cli.must_gather.common import pods
from mas.cli.must_gather.dependencies import sls


def _slsCfg(name, url, namespace=None):
    """Build a fake SlsCfg resource with the given URL."""
    cfg = Mock()
    cfg.metadata.name = name
    cfg.metadata.namespace = namespace
    cfg.spec.config.url = url
    return cfg


def _fakeClient(slsCfgsByNamespace, licenseServiceNamespaces):
    """Build a fake DynamicClient serving SlsCfg per core namespace and LicenseService per SLS namespace.

    Listing SlsCfg without a namespace returns every SlsCfg, as the real API does.
    """
    allCfgs = []
    for namespace, cfgs in slsCfgsByNamespace.items():
        for cfg in cfgs:
            cfg.metadata.namespace = namespace
            allCfgs.append(cfg)

    def getSlsCfgs(namespace=None):
        return Mock(items=slsCfgsByNamespace.get(namespace, []) if namespace else allCfgs)

    def getLicenseServices(namespace=None):
        return Mock(items=[Mock()] if namespace in licenseServiceNamespaces else [])

    slsCfgApi = Mock()
    slsCfgApi.get.side_effect = getSlsCfgs
    licenseApi = Mock()
    licenseApi.get.side_effect = getLicenseServices
    client = Mock()
    client.resources.get.side_effect = lambda **kw: slsCfgApi if kw.get("kind") == "SlsCfg" else licenseApi
    return client


class TestSLSNamespaceFromUrl:
    """Test parsing of the SLS namespace out of a SlsCfg URL."""

    @pytest.mark.parametrize(
        "url,expected",
        [
            ("https://sls.ibm-sls.svc", "ibm-sls"),
            ("https://sls.mas-inst1-sls.svc.cluster.local", "mas-inst1-sls"),
            ("https://sls.mas-inst1-sls.apps.example.com", "mas-inst1-sls"),
            ("https://sls", None),
            ("", None),
            (None, None),
        ],
    )
    def test_namespace_from_url(self, url, expected):
        """Test that the namespace is taken from the second host label.

        GIVEN a SlsCfg URL in service or route form
        WHEN _slsNamespaceFromUrl is called
        THEN the namespace is returned, or None when there is none.
        """
        assert sls._slsNamespaceFromUrl(url) == expected


class TestDiscoverSLSForInstances:
    """Test that the SLS bound to MAS instances is found from their SlsCfg."""

    def test_returns_only_sls_bound_to_instance(self):
        """Test other tenants' SLS namespaces are not returned.

        GIVEN two instances each using their own SLS
        WHEN discovery is scoped to one instance
        THEN only that instance's SLS namespace is returned.
        """
        client = _fakeClient(
            {"mas-a-core": [_slsCfg("a", "https://sls.mas-a-sls.svc")], "mas-b-core": [_slsCfg("b", "https://sls.mas-b-sls.svc")]},
            {"mas-a-sls", "mas-b-sls"},
        )
        assert sls._discoverSLSNamespacesForInstances(client, ["a"]) == {"mas-a-sls"}

    def test_no_instance_ids_resolves_every_instance_in_cluster(self):
        """Test that without instance IDs every MAS instance's SLS is resolved, and unbound SLS is not.

        GIVEN two instances using their own SLS and a third SLS no instance uses
        WHEN discovery is run without instance IDs
        THEN only the SLS namespaces bound to an instance are returned.
        """
        client = _fakeClient(
            {"mas-a-core": [_slsCfg("a", "https://sls.mas-a-sls.svc")], "mas-b-core": [_slsCfg("b", "https://sls.mas-b-sls.svc")]},
            {"mas-a-sls", "mas-b-sls", "mas-unrelated-sls"},
        )
        assert sls._discoverSLSNamespacesForInstances(client) == {"mas-a-sls", "mas-b-sls"}

    def test_slscfg_outside_a_core_namespace_is_ignored(self):
        """Test only SlsCfg resources in mas-<id>-core namespaces are used.

        GIVEN a SlsCfg in a namespace that is not a MAS core namespace
        WHEN discovery is run without instance IDs
        THEN its SLS is not returned.
        """
        client = _fakeClient({"default": [_slsCfg("x", "https://sls.mas-x-sls.svc")]}, {"mas-x-sls"})
        assert sls._discoverSLSNamespacesForInstances(client) == set()

    def test_shared_sls_is_returned_once(self):
        """Test instances sharing one SLS resolve to a single namespace.

        GIVEN two instances using the same SLS
        WHEN discovery is scoped to both
        THEN the shared namespace is returned once.
        """
        cfg = [_slsCfg("x", "https://sls.ibm-sls.svc")]
        client = _fakeClient({"mas-a-core": cfg, "mas-b-core": cfg}, {"ibm-sls"})
        assert sls._discoverSLSNamespacesForInstances(client, ["a", "b"]) == {"ibm-sls"}

    def test_url_without_license_service_is_ignored(self):
        """Test a parsed namespace is only trusted if it holds a LicenseService.

        GIVEN a SlsCfg pointing at an external host whose second label is not an SLS namespace here
        WHEN discovery is scoped to the instance
        THEN nothing is returned.
        """
        client = _fakeClient({"mas-a-core": [_slsCfg("a", "https://sls.external.example.com")]}, {"mas-b-sls"})
        assert sls._discoverSLSNamespacesForInstances(client, ["a"]) == set()

    def test_unreadable_slscfg_returns_nothing(self):
        """Test a permission error never falls back to collecting every SLS.

        GIVEN reading the SlsCfg of an instance raises an error
        WHEN discovery is scoped to the instance
        THEN nothing is returned.
        """
        client = Mock()
        client.resources.get.return_value.get.side_effect = Exception("forbidden")
        assert sls._discoverSLSNamespacesForInstances(client, ["a"]) == set()


class TestAddSLSToCollectionPlan:
    """Test the order in which addSLSToCollectionPlan picks which SLS to collect."""

    @patch("mas.cli.must_gather.dependencies.sls._generateSLSCollectionTasks", return_value=[("t", None)])
    @patch("mas.cli.must_gather.dependencies.sls._discoverSLSNamespacesForInstances")
    @patch("mas.cli.must_gather.dependencies.sls._discoverSLSNamespaces", return_value={"mas-a-sls", "mas-b-sls", "mas-c-sls"})
    def test_explicit_namespaces_take_precedence(self, mockAll, mockForInstances, mockTasks):
        """Test --sls-namespaces is used first and the SlsCfg lookup is skipped.

        GIVEN both slsNamespaceFilter and masInstanceIds are given
        WHEN SLS is added to the plan
        THEN only the explicit namespace is added and the SlsCfg lookup is not run.
        """
        plan = Mock()
        sls.addSLSToCollectionPlan(plan, Mock(), "/tmp/out", False, [], masInstanceIds=["a"], slsNamespaceFilter=["mas-b-sls"])
        assert [c.args[0] for c in plan.addGroup.call_args_list] == ["mas-b-sls"]
        mockForInstances.assert_not_called()

    @patch("mas.cli.must_gather.dependencies.sls._discoverSLSNamespaces", return_value={"mas-a-sls"})
    def test_explicit_namespaces_that_do_not_exist_raise(self, mockAll):
        """Test requesting only unknown SLS namespaces is an error.

        GIVEN slsNamespaceFilter names no existing SLS namespace
        WHEN SLS is added to the plan
        THEN SLSNotFoundError is raised and nothing is added.
        """
        plan = Mock()
        with pytest.raises(sls.SLSNotFoundError):
            sls.addSLSToCollectionPlan(plan, Mock(), "/tmp/out", False, [], slsNamespaceFilter=["nope"])
        plan.addGroup.assert_not_called()

    @patch("mas.cli.must_gather.dependencies.sls._generateSLSCollectionTasks", return_value=[("t", None)])
    @patch("mas.cli.must_gather.dependencies.sls._discoverSLSNamespacesForInstances", return_value={"mas-a-sls"})
    @patch("mas.cli.must_gather.dependencies.sls._discoverSLSNamespaces", return_value={"mas-a-sls", "mas-b-sls"})
    def test_instance_ids_use_the_bound_sls(self, mockAll, mockForInstances, mockTasks):
        """Test the SLS bound to the instance is collected when no namespace is given.

        GIVEN two SLS namespaces in the cluster and one bound to the instance
        WHEN only masInstanceIds is given
        THEN only the bound SLS is added to the plan.
        """
        plan = Mock()
        sls.addSLSToCollectionPlan(plan, Mock(), "/tmp/out", False, [], masInstanceIds=["a"])
        assert [c.args[0] for c in plan.addGroup.call_args_list] == ["mas-a-sls"]
        mockForInstances.assert_called_once_with(mockForInstances.call_args.args[0], ["a"])

    @patch("mas.cli.must_gather.dependencies.sls._generateSLSCollectionTasks", return_value=[("t", None)])
    @patch("mas.cli.must_gather.dependencies.sls._discoverSLSNamespacesForInstances", return_value={"mas-a-sls"})
    def test_no_options_resolves_all_instances(self, mockForInstances, mockTasks):
        """Test the SLS of every MAS instance is resolved when no option is given.

        GIVEN neither slsNamespaceFilter nor masInstanceIds
        WHEN SLS is added to the plan
        THEN the lookup runs for every MAS instance (None) and its SLS is added.
        """
        plan = Mock()
        sls.addSLSToCollectionPlan(plan, Mock(), "/tmp/out", False, [])
        assert mockForInstances.call_args.args[1] is None
        assert [c.args[0] for c in plan.addGroup.call_args_list] == ["mas-a-sls"]

    @patch("mas.cli.must_gather.dependencies.sls._discoverSLSNamespacesForInstances", return_value=set())
    @patch("mas.cli.must_gather.dependencies.sls._discoverSLSNamespaces", return_value={"mas-a-sls", "mas-b-sls"})
    def test_nothing_bound_raises_and_never_collects_all(self, mockAll, mockForInstances):
        """Test that no bound SLS is an error, not a fallback to every SLS.

        GIVEN SLS namespaces exist but none is bound to the MAS instance
        WHEN SLS is added to the plan
        THEN SLSNotFoundError names the instance and nothing is added.
        """
        plan = Mock()
        with pytest.raises(sls.SLSNotFoundError, match="MAS instance\\(s\\): a"):
            sls.addSLSToCollectionPlan(plan, Mock(), "/tmp/out", False, [], masInstanceIds=["a"])
        plan.addGroup.assert_not_called()

    @patch("mas.cli.must_gather.dependencies.sls._discoverSLSNamespacesForInstances", return_value=set())
    def test_nothing_bound_without_instance_ids_raises(self, mockForInstances):
        """Test the error also covers the case where no options are given.

        GIVEN no option and no MAS instance with an SLS in the cluster
        WHEN SLS is added to the plan
        THEN SLSNotFoundError is raised.
        """
        with pytest.raises(sls.SLSNotFoundError, match="any MAS instance"):
            sls.addSLSToCollectionPlan(Mock(), Mock(), "/tmp/out", False, [])


class TestPodLogRetry:
    """Test retry behaviour of _readPodLogWithRetry."""

    @patch("mas.cli.must_gather.common.pods.time.sleep")
    def test_retries_connection_errors_then_succeeds(self, mockSleep):
        """Test transient connection errors are retried.

        GIVEN the first two log reads raise a connection error
        WHEN _readPodLogWithRetry is called
        THEN the third attempt's logs are returned.
        """
        coreV1 = Mock()
        coreV1.read_namespaced_pod_log.side_effect = [ConnectionError("refused"), ConnectionError("refused"), "logs"]
        assert pods._readPodLogWithRetry(coreV1, "ns", "pod", "c") == "logs"
        assert coreV1.read_namespaced_pod_log.call_count == 3
        assert mockSleep.call_count == 2

    @patch("mas.cli.must_gather.common.pods.time.sleep")
    def test_raises_after_max_attempts(self, mockSleep):
        """Test the last error is raised once attempts are exhausted.

        GIVEN every log read raises a connection error
        WHEN _readPodLogWithRetry is called
        THEN the error is raised after the maximum number of attempts.
        """
        coreV1 = Mock()
        coreV1.read_namespaced_pod_log.side_effect = ConnectionError("refused")
        with pytest.raises(ConnectionError):
            pods._readPodLogWithRetry(coreV1, "ns", "pod", "c")
        assert coreV1.read_namespaced_pod_log.call_count == pods.LOG_READ_MAX_ATTEMPTS

    @patch("mas.cli.must_gather.common.pods.time.sleep")
    def test_api_exception_not_retried(self, mockSleep):
        """Test Kubernetes API errors are not retried.

        GIVEN the log read raises an ApiException
        WHEN _readPodLogWithRetry is called
        THEN it is raised immediately without retrying.
        """
        coreV1 = Mock()
        coreV1.read_namespaced_pod_log.side_effect = ApiException(status=400)
        with pytest.raises(ApiException):
            pods._readPodLogWithRetry(coreV1, "ns", "pod", "c")
        assert coreV1.read_namespaced_pod_log.call_count == 1
        mockSleep.assert_not_called()
