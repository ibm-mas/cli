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

"""
Unit tests for the Kafka values that the Maximo Operator Catalog defines.

  GIVEN a catalog with Kafka values (or an old catalog without them)
  WHEN getCatalogKafka reads them for strimzi or redhat
  THEN the version and channel of that provider are returned, empty strings when the catalog has none

  GIVEN the Kafka version to deploy and the operator channel from the catalog
  WHEN checkKafkaChannel looks the channel up on the cluster
  THEN an error is returned only when the channel is missing, and only when the version is on the
       same side of Kafka 4.0 as the catalog's version
"""

from unittest.mock import MagicMock, patch

from mas.cli.common.kafkaCatalog import checkKafkaChannel, getCatalogKafka

CATALOG_4X = {
    "kafka_strimzi_server_version": "4.3.2",
    "kafka_strimzi_operator_channel": "strimzi-1.x",
    "kafka_amq_server_version": "4.2.0",
    "kafka_amq_operator_channel": "stable",
}
CATALOG_3X = {
    "kafka_strimzi_server_version": "3.9.0",
    "kafka_strimzi_operator_channel": "strimzi-0.45.x",
    "kafka_amq_server_version": "3.9.0",
    "kafka_amq_operator_channel": "amq-streams-2.9.x",
}


class TestGetCatalogKafka:
    def test_strimzi(self):
        assert getCatalogKafka(CATALOG_4X, "strimzi") == ("4.3.2", "strimzi-1.x")

    def test_redhat_reads_the_amq_values(self):
        assert getCatalogKafka(CATALOG_3X, "redhat") == ("3.9.0", "amq-streams-2.9.x")

    def test_catalog_without_kafka_values(self):
        assert getCatalogKafka({"mongo_extras_version_default": "8.0.20"}, "strimzi") == ("", "")

    def test_no_catalog(self):
        assert getCatalogKafka(None, "strimzi") == ("", "")

    def test_provider_without_catalog_values(self):
        assert getCatalogKafka(CATALOG_4X, "ibm") == ("", "")


class TestCheckKafkaChannel:
    @patch("mas.cli.common.kafkaCatalog.getChannelHeadCSV", return_value="strimzi-cluster-operator.v1.4.0")
    def test_channel_available(self, mockHead):
        assert checkKafkaChannel(MagicMock(), CATALOG_4X, "strimzi", "4.3.2") is None
        mockHead.assert_called_once()
        assert mockHead.call_args[0][1:3] == ("strimzi-kafka-operator", "strimzi-1.x")

    @patch("mas.cli.common.kafkaCatalog.getChannelHeadCSV", return_value=None)
    def test_channel_missing(self, mockHead):
        error = checkKafkaChannel(MagicMock(), CATALOG_3X, "redhat", "3.9.0")
        assert error is not None
        assert "amq-streams-2.9.x" in error
        assert "amq-streams" in error

    @patch("mas.cli.common.kafkaCatalog.getChannelHeadCSV", return_value=None)
    def test_version_on_the_other_side_of_kafka_4_is_not_checked(self, mockHead):
        # 3.9.0 requested from a catalog that defines Kafka 4.x, the catalog channel does not apply
        assert checkKafkaChannel(MagicMock(), CATALOG_4X, "strimzi", "3.9.0") is None
        mockHead.assert_not_called()

    @patch("mas.cli.common.kafkaCatalog.getChannelHeadCSV", return_value=None)
    def test_catalog_without_kafka_values_is_not_checked(self, mockHead):
        assert checkKafkaChannel(MagicMock(), {}, "strimzi", "4.3.2") is None
        mockHead.assert_not_called()
