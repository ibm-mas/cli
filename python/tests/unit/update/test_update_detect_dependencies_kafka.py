# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

"""Reverse-engineered tests for UpdateApp.detectKafka.

All tests follow the GIVEN-WHEN-THEN convention.
"""

from unittest.mock import MagicMock, patch

from kubernetes.dynamic.exceptions import NotFoundError, ResourceNotFoundError

from mas.cli.update.app import UpdateApp

# ---------------------------------------------------------------------------
# Minimal stub
# ---------------------------------------------------------------------------


def _makeStub(kafkaProviderPreset="", kafkaNamespacePreset=""):
    """Return a minimal UpdateApp stub for Kafka tests."""

    class Stub(UpdateApp):
        def __init__(self):
            self._params = {}
            self.tuiMode = False
            self.printDescription = MagicMock()
            self.printHighlight = MagicMock()
            self.printWarning = MagicMock()
            self.promptForListSelect = MagicMock()
            self.noConfirm = False
            self.chosenCatalog = {
                "mongo_extras_version_default": "7.0.14",
                "db2_channel_default": "v12.1.0",
                "cpd_product_version_default": "5.2.0",
            }
            self.args = MagicMock()
            self._dynClient = MagicMock()

        def isSNO(self):
            return False

        def getParam(self, key):
            return self._params.get(key, "")

        def setParam(self, key, value):
            self._params[key] = value

    stub = Stub()
    if kafkaProviderPreset:
        stub.setParam("kafka_provider", kafkaProviderPreset)
    if kafkaNamespacePreset:
        stub.setParam("kafka_namespace", kafkaNamespacePreset)
    return stub


def _kafkaItem(namespace):
    """Build a minimal Kafka item dict."""
    return {"metadata": {"namespace": namespace}}


def _subItem(name):
    """Build a minimal Subscription item dict with the given spec.name."""
    return {"spec": {"name": name}}


def _mockKafkaAndSub(stub, kafkaItems, subItems):
    """Wire two sequential resources.get calls: Kafka API then Subscription API."""
    mockKafkaApi = MagicMock()
    mockSubApi = MagicMock()
    mockKafkaApi.get.return_value.to_dict.return_value = {"items": kafkaItems}
    mockSubApi.get.return_value.to_dict.return_value = {"items": subItems}
    stub.dynamicClient.resources.get.side_effect = [mockKafkaApi, mockSubApi]


def _crdNotFound(stub):
    """Wire stub to raise ResourceNotFoundError on the first resources.get call."""
    stub.dynamicClient.resources.get.side_effect = ResourceNotFoundError(MagicMock())


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_detectKafka_crd_not_installed_returns_not_installed():
    """Test detectKafka when the Kafka CRD is absent.

    GIVEN resources.get raises ResourceNotFoundError for the Kafka CRD
    WHEN detectKafka is called
    THEN ok=True and message contains "not installed".
    """
    stub = _makeStub()
    _crdNotFound(stub)

    result = stub.detectKafka()

    assert result.ok is True
    assert "not available in the cluster" in result.message


def test_detectKafka_zero_instances_returns_none_found():
    """Test detectKafka when the Kafka CRD exists but has no instances.

    GIVEN the Kafka items list is empty and no kafka_namespace is preset
    WHEN detectKafka is called
    THEN ok=True and message contains "No Apache Kafka instances found".
    """
    stub = _makeStub()
    mockKafkaApi = MagicMock()
    mockKafkaApi.get.return_value.to_dict.return_value = {"items": []}
    stub.dynamicClient.resources.get.return_value = mockKafkaApi

    result = stub.detectKafka()

    assert result.ok is True
    assert "Found no Kafkas" in result.message


def test_detectKafka_amq_subscription_sets_redhat_provider():
    """Test detectKafka sets kafka_provider="redhat" for AMQ Streams subscription.

    GIVEN one Kafka instance and an AMQ Streams Subscription (spec.name="amq-streams")
    WHEN detectKafka is called
    THEN ok=True, kafka_provider="redhat", kafka_namespace set to the instance namespace.
    """
    stub = _makeStub()
    _mockKafkaAndSub(stub, [_kafkaItem("kafka-ns")], [_subItem("amq-streams")])

    result = stub.detectKafka()

    assert result.ok is True
    assert stub.getParam("kafka_provider") == "redhat"
    assert stub.getParam("kafka_namespace") == "kafka-ns"


def test_detectKafka_strimzi_subscription_sets_strimzi_provider():
    """Test detectKafka sets kafka_provider="strimzi" for Strimzi subscription.

    GIVEN one Kafka instance and a Strimzi Subscription (spec.name="strimzi-kafka-operator")
    WHEN detectKafka is called
    THEN ok=True, kafka_provider="strimzi".
    """
    stub = _makeStub()
    _mockKafkaAndSub(stub, [_kafkaItem("kafka-ns")], [_subItem("strimzi-kafka-operator")])

    result = stub.detectKafka()

    assert result.ok is True
    assert stub.getParam("kafka_provider") == "strimzi"


def test_detectKafka_no_subscription_match_returns_ok_false():
    """Test detectKafka returns ok=False when no known Subscription is found.

    GIVEN one Kafka instance but no amq-streams or strimzi subscription
    WHEN detectKafka is called
    THEN ok=False and message contains "Unable to determine".
    """
    stub = _makeStub()
    _mockKafkaAndSub(stub, [_kafkaItem("kafka-ns")], [_subItem("some-other-operator")])

    result = stub.detectKafka()

    assert result.ok is False
    assert "Unable to determine" in result.message


def test_detectKafka_multiple_namespaces_prompts_for_selection():
    """Test detectKafka with instances in multiple namespaces prompts the user.

    GIVEN instances in namespaces "z-kafka" and "a-kafka" on the interactive CLI path
    WHEN detectKafka is called
    THEN promptForListSelect is called with the sorted namespace list so the
         user chooses which one to target.
    """
    stub = _makeStub()
    _mockKafkaAndSub(
        stub,
        [_kafkaItem("z-kafka"), _kafkaItem("a-kafka")],
        [_subItem("amq-streams")],
    )

    result = stub.detectKafka()

    stub.promptForListSelect.assert_called_once_with("Select namespace", ["a-kafka", "z-kafka"], "kafka_namespace")
    # The check itself succeeds — the namespace param is set by the prompt
    # (mocked here), and the provider was detected from the subscription.
    assert result.ok is True


def test_detectKafka_multiple_namespaces_blocked_in_tui_mode():
    """Test detectKafka blocks with guidance when in multiple namespaces under the TUI.

    GIVEN instances in namespaces "z-kafka" and "a-kafka" and tuiMode enabled
    WHEN detectKafka is called
    THEN ok=False and the message directs the user to the non-interactive CLI
         with an explicit --kafka-namespace argument.
    """
    stub = _makeStub()
    stub.tuiMode = True
    _mockKafkaAndSub(
        stub,
        [_kafkaItem("z-kafka"), _kafkaItem("a-kafka")],
        [_subItem("amq-streams")],
    )

    result = stub.detectKafka()

    assert result.ok is False
    assert "--kafka-namespace" in result.message


def test_detectKafka_preset_provider_skips_subscription_lookup():
    """Test detectKafka skips the Subscription API call when kafka_provider is preset.

    GIVEN kafka_provider is already set to "strimzi" and kafka_namespace is preset
    WHEN detectKafka is called
    THEN only one resources.get call is made (Kafka CRD), not a second for Subscriptions,
         and ok=True.
    """
    stub = _makeStub(kafkaProviderPreset="strimzi", kafkaNamespacePreset="kafka-ns")
    mockKafkaApi = MagicMock()
    mockKafkaApi.get.return_value.to_dict.return_value = {"items": [_kafkaItem("kafka-ns")]}
    stub.dynamicClient.resources.get.return_value = mockKafkaApi

    result = stub.detectKafka()

    assert result.ok is True
    # Only the Kafka CRD lookup should have been called once; no Subscription lookup
    assert stub.dynamicClient.resources.get.call_count == 1


def test_detectKafka_not_found_error_returns_not_installed():
    """Test detectKafka treats NotFoundError the same as ResourceNotFoundError.

    GIVEN resources.get raises NotFoundError for the Kafka CRD
    WHEN detectKafka is called
    THEN ok=True and message contains "not installed".
    """
    stub = _makeStub()
    stub.dynamicClient.resources.get.side_effect = NotFoundError(MagicMock())

    result = stub.detectKafka()

    assert result.ok is True
    assert "not available in the cluster" in result.message


# ---------------------------------------------------------------------------
# Kafka version defined by the catalog (3.x ZooKeeper and 4.x KRaft)
# ---------------------------------------------------------------------------

_CATALOG_4X = {"kafka_strimzi_server_version": "4.3.2", "kafka_strimzi_operator_channel": "strimzi-1.x"}
_CATALOG_3X = {"kafka_strimzi_server_version": "3.9.0", "kafka_strimzi_operator_channel": "strimzi-0.45.x"}


def _kafkaItemWithVersion(namespace, version):
    """Build a Kafka item dict that reports a running Kafka version."""
    return {"metadata": {"namespace": namespace}, "status": {"kafkaVersion": version}}


def _stubWithCatalog(catalog, currentVersion):
    stub = _makeStub(kafkaProviderPreset="strimzi", kafkaNamespacePreset="kafka-ns")
    stub.chosenCatalog = catalog
    mockKafkaApi = MagicMock()
    mockKafkaApi.get.return_value.to_dict.return_value = {"items": [_kafkaItemWithVersion("kafka-ns", currentVersion)]}
    stub.dynamicClient.resources.get.return_value = mockKafkaApi
    return stub


def test_detectKafka_v1beta2_only_operator_is_found():
    """Test detectKafka finds a Kafka 3.x instance when only v1beta2 is served.

    GIVEN the operator only serves kafka.strimzi.io/v1beta2 (Kafka 3.x with ZooKeeper)
    WHEN detectKafka is called
    THEN the v1beta2 API is used and the instance is found.
    """
    stub = _makeStub(kafkaProviderPreset="strimzi", kafkaNamespacePreset="kafka-ns")
    mockKafkaApi = MagicMock()
    mockKafkaApi.get.return_value.to_dict.return_value = {"items": [_kafkaItem("kafka-ns")]}
    stub.dynamicClient.resources.get.side_effect = [ResourceNotFoundError(MagicMock()), mockKafkaApi]

    result = stub.detectKafka()

    assert result.ok is True
    assert stub.dynamicClient.resources.get.call_args_list[1].kwargs["api_version"] == "kafka.strimzi.io/v1beta2"
    assert "will be updated" in result.message


def test_detectKafka_catalog_with_kafka_3x_leaves_the_instance_alone():
    """Test detectKafka reports no change when the catalog defines Kafka 3.x.

    GIVEN a catalog that defines Kafka 3.9.0 and a running Kafka 3.9.0 instance
    WHEN detectKafka is called
    THEN ok=True and the message says the instance will not be changed.
    """
    stub = _stubWithCatalog(_CATALOG_3X, "3.9.0")

    result = stub.detectKafka()

    assert result.ok is True
    assert "will not be changed" in result.message


@patch("mas.cli.update.app.checkKafkaChannel", return_value=None)
def test_detectKafka_catalog_with_kafka_4x_migrates_zookeeper_to_kraft(mockCheck):
    """Test detectKafka reports the migration to KRaft for a 3.x instance and a 4.x catalog.

    GIVEN a catalog that defines Kafka 4.3.2 and a running Kafka 3.9.0 instance
    WHEN detectKafka is called
    THEN ok=True and the message says the instance will be migrated from ZooKeeper to KRaft.
    """
    stub = _stubWithCatalog(_CATALOG_4X, "3.9.0")

    result = stub.detectKafka()

    assert result.ok is True
    assert "ZooKeeper to KRaft" in result.message
    mockCheck.assert_called_once()


@patch("mas.cli.update.app.checkKafkaChannel", return_value="channel strimzi-1.x is not available")
def test_detectKafka_missing_operator_channel_blocks_the_update(mockCheck):
    """Test detectKafka blocks the update when the catalog's operator channel is missing.

    GIVEN a catalog that defines Kafka 4.3.2 but its operator channel is not on the cluster
    WHEN detectKafka is called
    THEN ok=False with the channel error.
    """
    stub = _stubWithCatalog(_CATALOG_4X, "3.9.0")

    result = stub.detectKafka()

    assert result.ok is False
    assert "strimzi-1.x" in result.message
