#!/bin/bash

echo "Install Ansible Collections"
echo "==========================="
echo "GitHub reference = ${GITHUB_REF_TYPE}/${GITHUB_REF_NAME}"
echo "Artifactory = ${ARTIFACTORY_GENERIC_RELEASE_URL}"
echo "Contents of /tmp/install/:"
ls -l /tmp/install/
echo ""

download_branch_build() {
    local branch_name="$1"
    local target_url="${ARTIFACTORY_GENERIC_RELEASE_URL}/ibm-mas/ansible-devops/branches/ibm-mas_devops-${branch_name}.tar.gz"
    local dest_file="/tmp/install/ibm-mas_devops.tar.gz"

    curl -s -H "Authorization:Bearer $ARTIFACTORY_TOKEN" "$target_url" -o "$dest_file"
    if tar -tzf "$dest_file" > /dev/null 2>&1; then
        echo "Installing ${branch_name} branch build of ansible-devops from Artifactory"
        ansible-galaxy collection install "$dest_file" -p "$ANSIBLE_COLLECTIONS_PATH"  --no-deps
        return 0
    fi
    return 1
}

# If the local file is present, defer to this
# Otherwise, check for a matching branch name in Artifactory
# Otherwise, check for the master branch in Artifactory
# Otherwise, install the most recent version from Galaxy
if [[ -e /tmp/install/ibm-mas_devops.tar.gz ]]; then
    echo "Installing local build of ansible-devops from archive"
    ansible-galaxy collection install /tmp/install/ibm-mas_devops.tar.gz -p $ANSIBLE_COLLECTIONS_PATH
elif [[ "$GITHUB_REF_TYPE" == "branch" ]]; then
    if ! download_branch_build "${GITHUB_REF_NAME}"; then
        echo "Branch archive not found, attempting to install master branch build of ansible-devops from Artifactory"
        if ! download_branch_build "master"; then
            echo "Installing release build of ansible-devops from Galaxy (branch build fallback)"
            ansible-galaxy collection install ibm.mas_devops  --no-deps
        fi
    fi
else
    echo "Installing release build of ansible-devops from Galaxy (tag build)"
    ansible-galaxy collection install ibm.mas_devops  --no-deps
fi
