#!/bin/bash

NO_GALAXY=false
while [[ $# -gt 0 ]]; do
    case "$1" in
    --no-galaxy)
        NO_GALAXY=true
        ;;
    *)
        echo "ERROR: unknown argument: $1 (only --no-galaxy is supported)" >&2
        exit 2
        ;;
    esac
    shift
done

echo "Install Ansible Collections"
echo "==========================="
echo "GitHub reference = ${GITHUB_REF_TYPE}/${GITHUB_REF_NAME}"
echo "Artifactory = ${ARTIFACTORY_GENERIC_RELEASE_URL}"
echo "Galaxy mode ...... $([[ "$NO_GALAXY" == "true" ]] && echo "disabled (--no-galaxy)" || echo "enabled")"
echo "Contents of /tmp/install/:"
ls -l /tmp/install/
echo ""

# -----------------------------------------------------------------------------
# Two modes:
#
#   (default)      ibm.mas_devops is installed from a local archive, the
#                  Artifactory branch build, or galaxy.ansible.com, with its
#                  galaxy.yml dependencies resolved from galaxy.
#
#   --no-galaxy    galaxy.ansible.com is never contacted (untrusted since the
#                  December 2026 compromise). The galaxy.yml dependencies are
#                  vendored under /tmp/install/collections (verified against
#                  their upstream git tags; see collections/README.md in the
#                  cli repo) and installed first with --no-deps; ibm.mas_devops
#                  itself then comes from a local archive, the ansible-devops
#                  GitHub branch source (built in-place with the same
#                  transformation the ansible-devops CI build applies), or the
#                  ansible-devops GitHub release -- also with --no-deps.
#
# The Dockerfile currently invokes this script with --no-galaxy; drop the flag
# there to return to galaxy once it is trusted again.
# -----------------------------------------------------------------------------

# Base URLs for --no-galaxy mode, overridable for testing or pinning
ANSIBLE_DEVOPS_REPO_URL="${ANSIBLE_DEVOPS_REPO_URL:-https://github.com/ibm-mas/ansible-devops}"
ANSIBLE_DEVOPS_RELEASE_URL="${ANSIBLE_DEVOPS_RELEASE_URL:-${ANSIBLE_DEVOPS_REPO_URL}/releases}"

if [[ "$NO_GALAXY" == "true" ]]; then

    install_tarballs() {
        echo "Installing $*"
        ansible-galaxy collection install "$@" -p "$ANSIBLE_COLLECTIONS_PATH" --force --no-deps || exit 1
    }

    # 1. Dependency collections (vendored, verified -- see collections/README.md)
    if [ -d /tmp/install/collections ] && ls /tmp/install/collections/*.tar.gz >/dev/null 2>&1; then
        install_tarballs /tmp/install/collections/*.tar.gz
    else
        echo "WARNING: no vendored dependency collections in /tmp/install/collections, the image will rely on the cli-base ansible bundle versions only"
    fi
    echo ""

    # 2. ibm.mas_devops itself
    # Download a pre-built collection archive from the latest ansible-devops
    # GitHub release (the fixed asset name makes releases/latest/download work
    # with a plain redirect -- no API call, no rate limits)
    download_from_release() {
        local url="${ANSIBLE_DEVOPS_RELEASE_URL}/latest/download/ibm-mas_devops.tar.gz"
        echo "Installing release build of ansible-devops from ${url}"
        curl -fsSL "$url" -o /tmp/install/ibm-mas_devops.tar.gz
    }

    # Download the ansible-devops branch source archive from GitHub, apply the
    # same version/catalog transformation the ansible-devops CI build applies
    # (build/bin/prepare-collection.sh), build the collection and install it.
    # This removes the dependency on an ansible-devops Artifactory build having
    # already run: as soon as changes are pushed to an ansible-devops branch,
    # the cli can be built from them (same model as the python-devops git
    # install).
    download_and_build_branch() {
        local branch_name=$1
        local workdir=/tmp/ansible-devops
        local archive_url="${ANSIBLE_DEVOPS_REPO_URL}/archive/${branch_name}.tar.gz"

        echo "Installing ${branch_name} branch build of ansible-devops from ${archive_url}"
        curl -fsSL "$archive_url" -o /tmp/ansible-devops.tar.gz || return 1

        rm -rf "$workdir"
        mkdir -p "$workdir"
        tar -xzf /tmp/ansible-devops.tar.gz -C "$workdir" --strip-components=1 || return 1

        if [ ! -f "$workdir/build/bin/prepare-collection.sh" ]; then
            echo "prepare-collection.sh not found in the ${branch_name} branch (branch predates the galaxy-free build changes?)"
            return 1
        fi

        # Informational dev version only: release builds get real versions from
        # the release archives
        local safe_branch=$(echo "$branch_name" | sed 's/[^A-Za-z0-9-]/-/g')
        bash "$workdir/build/bin/prepare-collection.sh" "$workdir" "100.0.0-${safe_branch}" || return 1

        (cd "$workdir/ibm/mas_devops" && ansible-galaxy collection build --output-path "$workdir") || return 1
        cp "$workdir"/ibm-mas_devops-*.tar.gz /tmp/install/ibm-mas_devops.tar.gz
    }

    # If the local file is present, defer to this
    # Otherwise, install from the matching branch in ansible-devops (falling back
    # to the master branch), like the python-devops install
    # Otherwise, install the latest release from the ansible-devops GitHub releases
    if [[ -e /tmp/install/ibm-mas_devops.tar.gz ]]; then
        echo "Installing local build of ansible-devops from archive"
    elif [[ "$GITHUB_REF_TYPE" == "branch" ]]; then
        if ! download_and_build_branch "${GITHUB_REF_NAME}"; then
            echo "Branch build of ansible-devops not available, falling back to the master branch"
            if ! download_and_build_branch "master"; then
                echo "Master branch build of ansible-devops not available, falling back to the latest release"
                download_from_release || { echo "ERROR: unable to install ansible-devops from branch, master or latest release" >&2; exit 1; }
            fi
        fi
    else
        download_from_release || { echo "ERROR: unable to install ansible-devops from the latest release" >&2; exit 1; }
    fi

    install_tarballs /tmp/install/ibm-mas_devops.tar.gz

else

    download_branch_build() {
        local branch_name="$1"
        local target_url="${ARTIFACTORY_GENERIC_RELEASE_URL}/ibm-mas/ansible-devops/branches/ibm-mas_devops-${branch_name}.tar.gz"
        local dest_file="/tmp/install/ibm-mas_devops.tar.gz"

        curl -s -H "Authorization:Bearer $ARTIFACTORY_TOKEN" "$target_url" -o "$dest_file"
        if tar -tzf "$dest_file" > /dev/null 2>&1; then
            echo "Installing ${branch_name} branch build of ansible-devops from Artifactory"
            ansible-galaxy collection install "$dest_file" -p "$ANSIBLE_COLLECTIONS_PATH"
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
                ansible-galaxy collection install ibm.mas_devops
            fi
        fi
    else
        echo "Installing release build of ansible-devops from Galaxy (tag build)"
        ansible-galaxy collection install ibm.mas_devops
    fi

fi
