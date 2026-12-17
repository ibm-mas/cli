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
Kafka version and operator channel as defined by the Maximo Operator Catalog.

Each catalog carries, for both Strimzi and Red Hat AMQ Streams:
  kafka_<strimzi|amq>_server_version     - the Kafka version to deploy
  kafka_<strimzi|amq>_operator_channel   - the OLM channel of the operator that runs it

Catalogs that were released before these values existed do not carry them, in that case no value is returned and the
kafka role in ansible-devops decides.
"""

from typing import Any, Dict, Optional, Tuple

from mas.devops.olm import getChannelHeadCSV
from mas.devops.utils import isVersionEqualOrAfter

# kafka_provider -> (prefix of the catalog values, name of the operator package)
_PROVIDERS = {
    "strimzi": ("strimzi", "strimzi-kafka-operator"),
    "redhat": ("amq", "amq-streams"),
}


def getCatalogKafka(catalog: Optional[Dict[str, Any]], provider: str) -> Tuple[str, str]:
    """Kafka version and operator channel from the catalog, an empty string for a value that the catalog does not have."""
    if catalog is None or provider not in _PROVIDERS:
        return "", ""
    prefix = _PROVIDERS[provider][0]
    return str(catalog.get(f"kafka_{prefix}_server_version", "") or ""), str(catalog.get(f"kafka_{prefix}_operator_channel", "") or "")


def _isKRaft(version: str) -> bool:
    return isVersionEqualOrAfter("4.0.0", version)


def checkKafkaChannel(dynClient, catalog: Optional[Dict[str, Any]], provider: str, kafkaVersion: str) -> Optional[str]:
    """Check that the operator channel of the catalog is available on the cluster.

    The channel in the catalog belongs to the catalog's Kafka version, so it is only checked when the Kafka version
    being deployed is on the same side of Kafka 4.0 (ZooKeeper or KRaft) as the catalog's.

    Returns an error message when the channel is not available, otherwise None.
    """
    catalogVersion, channel = getCatalogKafka(catalog, provider)
    if channel == "" or catalogVersion == "" or kafkaVersion == "" or _isKRaft(kafkaVersion) != _isKRaft(catalogVersion):
        return None

    packageName = _PROVIDERS[provider][1]
    if getChannelHeadCSV(dynClient, packageName, channel) is None:
        return (
            f"Kafka {kafkaVersion} requires channel '{channel}' of the '{packageName}' operator, but this channel is not available in the "
            "catalogs on the target cluster. Check that the Red Hat operator catalogs (or your mirrored catalogs) provide it"
        )
    return None
