# Vendored Ansible collection dependencies

This directory holds the `galaxy.yml` dependencies of `ibm.mas_devops` as galaxy-format tarballs, installed by `install-ansible-collections.sh --no-galaxy` (the mode the Dockerfile currently uses) so that the cli image build never contacts galaxy.ansible.com, which has been untrusted since the December 2026 compromise.

This is a **short-term measure**: when galaxy is trusted again, drop the `--no-galaxy` flag from the Dockerfile and delete this directory — the script's default mode installs from galaxy with normal dependency resolution.

The tarballs are copied from the [ansible-devops](https://github.com/ibm-mas/ansible-devops) repository's `lint-deps/` directory, where they are verified against their upstream GitHub release tags with `scripts/verify_collection_tarballs.py` (see that repo's `lint-deps/README.md` for provenance and the verification record). When ansible-devops refreshes its vendored set, re-copy the tarballs here — the versions must satisfy the `galaxy.yml` dependency ranges of the `ibm.mas_devops` the image installs.

| Collection | Vendored |
|---|---|
| amazon.aws | 12.2.0 |
| ansible.utils | 6.0.2 |
| community.general | 12.6.0 |
| ibm.cloudcollection | 1.51.0 |
| kubernetes.core | 7.0.0 |

The install overrides the older kubernetes.core / amazon.aws versions shipped by cli-base's `ansible` pip bundle and adds ibm.cloudcollection (not in the bundle at all).
