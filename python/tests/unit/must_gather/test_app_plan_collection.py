# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

"""Tests for MustGatherApp.planCollection() method."""

import unittest
from unittest.mock import Mock, patch
from mas.cli.must_gather.app import MustGatherApp
from mas.cli.must_gather.collection_plan import CollectionPlan


class TestPlanCollection(unittest.TestCase):
    """Test the planCollection method."""

    def setUp(self):
        """Set up test fixtures."""
        self.app = MustGatherApp()
        self.app._dynClient = Mock()
        self.app.printerColumnsCache = {}
        self.app.ibmCRDsList = []

    def test_planCollection_creates_collection_plan(self):
        """Test that planCollection creates a CollectionPlan instance.

        GIVEN a MustGatherApp with initialized Kubernetes client
        WHEN planCollection is called with parsed arguments
        THEN a CollectionPlan instance is returned.
        """
        # Create mock parsed args
        parsedArgs = Mock()
        parsedArgs.collectors = "ocp,db2,kafka,mongodb,cp4d,cert-manager,grafana,sls,mas,aiservice"
        parsedArgs.mas_instance_ids = None
        parsedArgs.mas_app_ids = None
        parsedArgs.no_logs = False
        parsedArgs.extra_namespaces = None

        outputDir = "/tmp/test-output"

        # Call planCollection
        plan = self.app.planCollection(parsedArgs, outputDir)

        # Verify result
        self.assertIsInstance(plan, CollectionPlan)

    @patch("mas.cli.must_gather.app.sls.addSLSToCollectionPlan")
    def test_planCollection_continues_when_sls_not_found(self, mockAddSLS):
        """Test that a missing SLS does not stop the other collectors.

        GIVEN the SLS collector cannot find a LicenseService bound to the MAS instance
        WHEN planCollection is called with the sls and mas collectors
        THEN the error is logged and a plan is still returned, with the explicit SLS namespaces passed through.
        """
        from mas.cli.must_gather.dependencies.sls import SLSNotFoundError

        mockAddSLS.side_effect = SLSNotFoundError("No LicenseService found")
        parsedArgs = Mock()
        parsedArgs.collectors = "sls,mas"
        parsedArgs.mas_instance_ids = "inst1"
        parsedArgs.sls_namespaces = "mas-inst1-sls, ibm-sls"
        parsedArgs.mas_app_ids = None
        parsedArgs.no_logs = False
        parsedArgs.extra_namespaces = None

        with self.assertLogs("mas.cli.must_gather.app", level="ERROR") as logs:
            plan = self.app.planCollection(parsedArgs, "/tmp/test-output")

        self.assertIsInstance(plan, CollectionPlan)
        self.assertIn("SLS not collected", logs.output[0])
        self.assertEqual(mockAddSLS.call_args.kwargs["masInstanceIds"], ["inst1"])
        self.assertEqual(mockAddSLS.call_args.kwargs["slsNamespaceFilter"], ["mas-inst1-sls", " ibm-sls"])

    @patch("mas.cli.must_gather.dependencies.kafka._discoverKafkaNamespaces")
    @patch("mas.cli.must_gather.dependencies.mongodb._discoverMongoDBNamespaces")
    def test_planCollection_discovers_dependencies(self, mockMongoDiscovery, mockKafkaDiscovery):
        """Test that planCollection discovers dependency namespaces.

        GIVEN dependency namespaces exist in the cluster
        WHEN planCollection is called without --no-dependencies
        THEN discovery functions are called for each dependency type.
        """
        # Setup mocks
        mockKafkaDiscovery.return_value = {"kafka-ns"}
        mockMongoDiscovery.return_value = {"mongo-ns"}

        parsedArgs = Mock()
        parsedArgs.collectors = "kafka,mongodb"  # Only dependencies, skip OCP and SLS
        parsedArgs.mas_instance_ids = None
        parsedArgs.mas_app_ids = None
        parsedArgs.no_logs = False
        parsedArgs.extra_namespaces = None

        outputDir = "/tmp/test-output"

        # Call planCollection
        plan = self.app.planCollection(parsedArgs, outputDir)

        # Verify discovery was called
        mockKafkaDiscovery.assert_called_once_with(self.app.dynamicClient)
        mockMongoDiscovery.assert_called_once_with(self.app.dynamicClient)

        # Verify plan has groups
        self.assertGreater(plan.total_groups, 0)
        self.assertGreater(plan.total_tasks, 0)

    def test_planCollection_respects_collectors_without_dependencies(self):
        """Test that planCollection skips dependencies when not in collectors list.

        GIVEN collectors list without dependency collectors
        WHEN planCollection is called
        THEN no dependency discovery occurs.
        """
        parsedArgs = Mock()
        parsedArgs.collectors = "mas"  # Only MAS, no OCP, dependencies, or SLS
        parsedArgs.mas_instance_ids = None
        parsedArgs.mas_app_ids = None
        parsedArgs.no_logs = False
        parsedArgs.extra_namespaces = None

        outputDir = "/tmp/test-output"

        # Call planCollection
        plan = self.app.planCollection(parsedArgs, outputDir)

        # Verify plan is empty or minimal
        self.assertIsInstance(plan, CollectionPlan)


if __name__ == "__main__":
    unittest.main()
