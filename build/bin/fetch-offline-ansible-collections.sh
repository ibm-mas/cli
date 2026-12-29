#!/bin/bash
# Copy the Galaxy-installed ansible collections out of an already published CLI image into the build context
# (image/cli/install/ansible_collections), so the image build does not need to reach Ansible Galaxy.
# install-ansible-collections.sh uses this directory instead of Galaxy when it is present.
#
# Usage: fetch-offline-ansible-collections.sh [source-image]
set -e

SOURCE_IMAGE="${1:-quay.io/ibmmas/cli:latest}"
SOURCE_PATH=/opt/app-root/lib64/python3.12/site-packages/ansible_collections
TARGET_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/image/cli/install/ansible_collections"

# Only the collections that install-ansible-collections.sh would have pulled from Galaxy (ibm.mas_devops and its
# non-bundled dependencies); the remaining collections are already present in the cli-base image.
COLLECTIONS="amazon/aws ibm/cloudcollection ibm/mas_devops kubernetes/core"

echo "Fetching ansible collections from ${SOURCE_IMAGE}"
# Collections are pure Python/YAML, so the platform of the source image does not matter
CID=$(docker create --platform linux/amd64 "${SOURCE_IMAGE}")
trap 'docker rm "${CID}" > /dev/null' EXIT

rm -rf "${TARGET_DIR}"
for COLLECTION in ${COLLECTIONS}; do
    mkdir -p "${TARGET_DIR}/$(dirname "${COLLECTION}")"
    docker cp "${CID}:${SOURCE_PATH}/${COLLECTION}" "${TARGET_DIR}/${COLLECTION}"
done

# Test fixtures are not needed at runtime
find "${TARGET_DIR}" -type d -name tests -prune -exec rm -rf {} +
du -sh "${TARGET_DIR}"
