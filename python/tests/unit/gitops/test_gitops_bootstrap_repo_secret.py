# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

"""Unit tests for the single ArgoCD repository Secret per URL guarantee of ``mas gitops-bootstrap``.

The bash helpers in ``functions/gitops_bootstrap`` run in a subprocess against a fake ``oc``
(see the ``harness`` fixture in ``conftest.py``).  All credentials used here are dummy values.
"""

import hashlib
import shutil

import pytest

pytestmark = pytest.mark.skipif(shutil.which("jq") is None, reason="jq is required")

REPO_URL = "https://ghe.example.com/org/envs"
PAT = "dummy-pat-value"  # pragma: allowlist secret
FAKE_KEY = "-----BEGIN RSA PRIVATE KEY-----\nZmFrZS1rZXk=\nbGluZS0y\n-----END RSA PRIVATE KEY-----"  # pragma: allowlist secret
PAT_ENV = {"APP_REPO_URL": REPO_URL, "APP_REPO_PAT": PAT}
APP_ENV = {
    "APP_REPO_URL": REPO_URL,
    "GITHUB_APP_ID": "123",
    "GITHUB_APP_INSTALLATION_ID": "456",
    "GITHUB_APP_PRIVATE_KEY": FAKE_KEY,
}
DEFAULT_NAME = "ghe-pat-secret"
LABEL = "argocd.argoproj.io/secret-type"


def hashName(url: str) -> str:
    """Return the expected collision name for a normalized URL."""
    return "ghe-repo-" + hashlib.sha256(url.encode()).hexdigest()[:8]


def normalize(harness, url: str, env=None) -> str:
    """Return the normalized form of a repository URL as computed by the bash helper."""
    result = harness.run(f'gitops_bootstrap_normalize_repo_url "{url}"', env=env)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


# --- Lookup and creation ---------------------------------------------------------------------------------------------


def test_creates_default_named_secret_when_none_exists(harness):
    """Test that a Secret is created when the namespace has no repository Secret.

    GIVEN no repository Secrets in the namespace
    WHEN the repository Secret is ensured with a PAT
    THEN ghe-pat-secret is created with the label and the PAT data.
    """
    result = harness.run(env=PAT_ENV)
    assert result.returncode == 0, result.stdout + result.stderr
    secret = harness.secrets()[DEFAULT_NAME]
    assert secret["metadata"]["labels"] == {LABEL: "repository"}
    assert harness.decoded(DEFAULT_NAME) == {"type": "git", "project": "mas", "url": REPO_URL, "username": "not-used", "password": PAT}


def test_reuses_secret_with_same_url_and_different_name(harness):
    """Test that a matching Secret is reused even when its name differs.

    GIVEN a repository Secret named custom-repo for the same URL
    WHEN the repository Secret is ensured
    THEN custom-repo is updated and no other Secret is created.
    """
    harness.seed(harness.repoSecret("custom-repo", REPO_URL))
    result = harness.run(env=PAT_ENV)
    assert result.returncode == 0, result.stdout + result.stderr
    assert list(harness.secrets()) == ["custom-repo"]
    assert harness.decoded("custom-repo")["password"] == PAT
    assert not [c for c in harness.writeCalls() if c.startswith("create -f")]


@pytest.mark.parametrize(
    "existing",
    [REPO_URL + "/", REPO_URL + ".git", "HTTPS://GHE.Example.com/org/envs", "https://user:token@ghe.example.com/org/envs.git/"],  # pragma: allowlist secret
)
def test_reuses_secret_with_equivalent_url_form(harness, existing):
    """Test that equivalent spellings of the URL match.

    GIVEN a Secret whose URL differs by trailing slash, .git, host case, scheme case or embedded credentials
    WHEN the repository Secret is ensured
    THEN the existing Secret is reused and its URL is rewritten to the configured value.
    """
    harness.seed(harness.repoSecret("custom-repo", existing))
    result = harness.run(env=PAT_ENV)
    assert result.returncode == 0, result.stdout + result.stderr
    assert list(harness.secrets()) == ["custom-repo"]
    assert harness.decoded("custom-repo")["url"] == REPO_URL


def test_ignores_secret_for_different_url(harness):
    """Test that Secrets for other repositories are left alone.

    GIVEN a repository Secret for a different URL named custom-repo
    WHEN the repository Secret is ensured
    THEN a new ghe-pat-secret is created and custom-repo is unchanged.
    """
    other = harness.repoSecret("custom-repo", "https://ghe.example.com/org/other")
    harness.seed(other)
    result = harness.run(env=PAT_ENV)
    assert result.returncode == 0, result.stdout + result.stderr
    assert harness.decoded(DEFAULT_NAME)["url"] == REPO_URL
    assert harness.secrets()["custom-repo"] == other


def test_default_name_taken_by_other_url_uses_hash_name(harness):
    """Test that another repository's connection is never overwritten.

    GIVEN ghe-pat-secret exists for a different repository URL
    WHEN the repository Secret is ensured
    THEN ghe-repo-<8 hex of sha256(normalized URL)> is created and ghe-pat-secret is untouched.
    """
    other = harness.repoSecret(DEFAULT_NAME, "https://ghe.example.com/org/other")
    harness.seed(other)
    result = harness.run(env=PAT_ENV)
    assert result.returncode == 0, result.stdout + result.stderr
    expected = hashName(REPO_URL)
    assert set(harness.secrets()) == {DEFAULT_NAME, expected}
    assert harness.secrets()[DEFAULT_NAME] == other
    assert harness.decoded(expected)["url"] == REPO_URL


def test_both_default_and_hash_names_taken_fails(harness):
    """Test that creation fails closed when no safe name is available.

    GIVEN ghe-pat-secret and the hash name exist for other purposes
    WHEN the repository Secret is ensured
    THEN it fails and writes nothing.
    """
    harness.seed(harness.repoSecret(DEFAULT_NAME, "https://ghe.example.com/org/a"), harness.repoSecret(hashName(REPO_URL), "https://ghe.example.com/org/b"))
    result = harness.run(env=PAT_ENV)
    assert result.returncode == 1
    assert "already exist" in result.stdout
    assert harness.writeCalls() == []


def test_secret_in_other_namespace_is_ignored(harness):
    """Test that only the target namespace is considered.

    GIVEN a Secret for the same URL in another namespace
    WHEN the repository Secret is ensured
    THEN a Secret is created in the target namespace and the other namespace is unchanged.
    """
    other = harness.repoSecret("custom-repo", REPO_URL, namespace="other-ns")
    harness.seed(other)
    result = harness.run(env=PAT_ENV)
    assert result.returncode == 0, result.stdout + result.stderr
    assert list(harness.secrets()) == [DEFAULT_NAME]
    assert harness.secrets("other-ns") == {"custom-repo": other}


def test_repo_creds_secret_is_not_a_match(harness):
    """Test that repository credential templates are not repository connections.

    GIVEN a repo-creds Secret with the same URL
    WHEN the repository Secret is ensured
    THEN a new repository Secret is created.
    """
    harness.seed(harness.repoSecret("creds", REPO_URL, secretTypeLabel="repo-creds"))
    result = harness.run(env=PAT_ENV)
    assert result.returncode == 0, result.stdout + result.stderr
    assert set(harness.secrets()) == {"creds", DEFAULT_NAME}


@pytest.mark.parametrize("secretType", ["helm", "oci"])
def test_helm_and_oci_secrets_are_not_reused(harness, secretType):
    """Test that only git Secrets are reused.

    GIVEN a repository Secret of type helm or oci with the same URL
    WHEN the repository Secret is ensured
    THEN the Secret is untouched and a new git Secret is created.
    """
    existing = harness.repoSecret("other-type", REPO_URL, secretType=secretType)
    harness.seed(existing)
    result = harness.run(env=PAT_ENV)
    assert result.returncode == 0, result.stdout + result.stderr
    assert harness.secrets()["other-type"] == existing
    assert harness.decoded(DEFAULT_NAME)["type"] == "git"


def test_secret_without_type_is_reused(harness):
    """Test that a repository Secret without a type is treated as git.

    GIVEN a repository Secret for the same URL with no type key
    WHEN the repository Secret is ensured
    THEN it is reused and the type is set to git.
    """
    harness.seed(harness.repoSecret("legacy", REPO_URL, secretType=None))
    result = harness.run(env=PAT_ENV)
    assert result.returncode == 0, result.stdout + result.stderr
    assert list(harness.secrets()) == ["legacy"]
    assert harness.decoded("legacy")["type"] == "git"


# --- URL normalization -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://github.ibm.com/Org/Repo", "https://github.ibm.com/org/repo"),
        ("https://GitHub.com/Org/Repo.git/", "https://github.com/org/repo"),
        ("https://api.github.com/Org/Repo", "https://api.github.com/org/repo"),
        ("https://ghe.example.com/Org/Repo", "https://ghe.example.com/Org/Repo"),
        ("https://gitlab.com/Org/Repo.git", "https://gitlab.com/Org/Repo"),
        ("https://user:pw@Host.example.com:8443/a/b/", "https://host.example.com:8443/a/b"),  # pragma: allowlist secret
    ],
)
def test_url_normalization_and_path_case_rules(harness, url, expected):
    """Test URL normalization and the host dependent path case rule.

    GIVEN repository URLs on GitHub and other hosts
    WHEN they are normalized
    THEN the path is lowercased only on GitHub hosts and credentials, .git and trailing slashes are removed.
    """
    assert normalize(harness, url) == expected


def test_enterprise_api_host_is_treated_as_github(harness):
    """Test that the GitHub Enterprise API host is case-insensitive.

    GIVEN GITHUB_ENTERPRISE_API_URL pointing at ghe.example.com
    WHEN a URL on that host is normalized
    THEN its path is lowercased.
    """
    env = {"GITHUB_ENTERPRISE_API_URL": "https://ghe.example.com/api/v3"}
    assert normalize(harness, "https://ghe.example.com/Org/Repo", env) == "https://ghe.example.com/org/repo"


def test_github_host_path_case_is_ignored_when_matching(harness):
    """Test that GitHub repository paths match case-insensitively.

    GIVEN a Secret for https://github.ibm.com/Org/Repo
    WHEN the repository Secret is ensured for https://github.ibm.com/org/repo
    THEN the existing Secret is reused.
    """
    harness.seed(harness.repoSecret("custom-repo", "https://github.ibm.com/Org/Repo"))
    result = harness.run(env={**PAT_ENV, "APP_REPO_URL": "https://github.ibm.com/org/repo"})
    assert result.returncode == 0, result.stdout + result.stderr
    assert list(harness.secrets()) == ["custom-repo"]


def test_other_host_path_case_is_significant_when_matching(harness):
    """Test that non GitHub repository paths match case-sensitively.

    GIVEN a Secret for https://git.example.com/Org/Repo
    WHEN the repository Secret is ensured for https://git.example.com/org/repo
    THEN a separate Secret is created.
    """
    harness.seed(harness.repoSecret("custom-repo", "https://git.example.com/Org/Repo"))
    result = harness.run(env={**PAT_ENV, "APP_REPO_URL": "https://git.example.com/org/repo"})
    assert result.returncode == 0, result.stdout + result.stderr
    assert set(harness.secrets()) == {"custom-repo", DEFAULT_NAME}


# --- Idempotency ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("env", [PAT_ENV, APP_ENV], ids=["pat", "github-app"])
def test_repeated_runs_are_idempotent(harness, env):
    """Test that running twice yields one unchanged Secret.

    GIVEN the repository Secret was ensured once
    WHEN it is ensured again with the same input
    THEN exactly one Secret exists and its data is identical.
    """
    assert harness.run(env=env).returncode == 0
    first = harness.decoded(DEFAULT_NAME)
    result = harness.run(env=env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert list(harness.secrets()) == [DEFAULT_NAME]
    assert harness.decoded(DEFAULT_NAME) == first


def test_repeated_runs_on_foreign_named_secret_never_create_another(harness):
    """Test that a pre-existing differently named Secret stays the only Secret.

    GIVEN a repository Secret named custom-repo
    WHEN the repository Secret is ensured three times
    THEN custom-repo remains the only Secret.
    """
    harness.seed(harness.repoSecret("custom-repo", REPO_URL))
    for _ in range(3):
        assert harness.run(env=PAT_ENV).returncode == 0
    assert list(harness.secrets()) == ["custom-repo"]


# --- Switching authentication ----------------------------------------------------------------------------------------


def test_pat_to_github_app_removes_pat_fields(harness):
    """Test that switching from PAT to GitHub App leaves no PAT fields.

    GIVEN a Secret created with a PAT
    WHEN the repository Secret is ensured with GitHub App authentication
    THEN username and password are gone and the GitHub App fields are present.
    """
    assert harness.run(env=PAT_ENV).returncode == 0
    result = harness.run(env=APP_ENV)
    assert result.returncode == 0, result.stdout + result.stderr
    data = harness.decoded(DEFAULT_NAME)
    assert "username" not in data and "password" not in data
    assert data["githubAppID"] == "123"
    assert data["githubAppInstallationID"] == "456"
    assert data["githubAppPrivateKey"].strip() == FAKE_KEY


def test_github_app_to_pat_removes_app_fields(harness):
    """Test that switching from GitHub App to PAT leaves no GitHub App fields.

    GIVEN a Secret created with GitHub App authentication and an enterprise API URL
    WHEN the repository Secret is ensured with a PAT
    THEN all githubApp* fields are gone and username and password are present.
    """
    assert harness.run(env={**APP_ENV, "GITHUB_ENTERPRISE_API_URL": "https://ghe.example.com/api/v3"}).returncode == 0
    assert "githubAppEnterpriseBaseUrl" in harness.decoded(DEFAULT_NAME)
    result = harness.run(env=PAT_ENV)
    assert result.returncode == 0, result.stdout + result.stderr
    data = harness.decoded(DEFAULT_NAME)
    assert not [k for k in data if k.startswith("githubApp")]
    assert data["username"] == "not-used" and data["password"] == PAT


def test_removed_proxy_and_insecure_flags_do_not_linger(harness):
    """Test that optional settings dropped between runs are removed.

    GIVEN a Secret created with a proxy and skip server verification
    WHEN the repository Secret is ensured without them
    THEN proxy and insecure are removed.
    """
    assert harness.run(env={**PAT_ENV, "GITHUB_PROXY": "http://proxy:3128", "GITHUB_SKIP_SERVER_VERIFICATION": "true"}).returncode == 0
    data = harness.decoded(DEFAULT_NAME)
    assert data["proxy"] == "http://proxy:3128" and data["insecure"] == "true"
    assert harness.run(env=PAT_ENV).returncode == 0
    data = harness.decoded(DEFAULT_NAME)
    assert "proxy" not in data and "insecure" not in data


def test_unmanaged_data_labels_annotations_and_metadata_are_preserved(harness):
    """Test that only managed keys are replaced on a reused Secret.

    GIVEN a matching Secret with extra data, labels and annotations, and stale GitHub App fields
    WHEN the repository Secret is ensured with a PAT
    THEN the extra data, labels, annotations and uid survive and the stale fields are removed.
    """
    existing = harness.repoSecret(
        "custom-repo",
        REPO_URL,
        data={"githubAppID": "9", "githubAppPrivateKey": "stale", "custom": "keep-me", "enableLfs": "true"},
        labels={"team": "gitops"},
        annotations={"note": "hand-made"},
    )
    harness.seed(existing)
    result = harness.run(env=PAT_ENV)
    assert result.returncode == 0, result.stdout + result.stderr
    secret = harness.secrets()["custom-repo"]
    assert secret["metadata"]["labels"] == {LABEL: "repository", "team": "gitops"}
    assert secret["metadata"]["annotations"] == {"note": "hand-made"}
    assert secret["metadata"]["uid"] == "uid-custom-repo"
    data = harness.decoded("custom-repo")
    assert data["custom"] == "keep-me" and data["enableLfs"] == "true"
    assert "githubAppID" not in data and "githubAppPrivateKey" not in data


def test_last_applied_annotation_with_old_credentials_is_dropped(harness):
    """Test that credentials left in the kubectl last-applied annotation are removed.

    GIVEN a matching Secret created by oc apply, whose last-applied annotation contains the old PAT
    WHEN the repository Secret is ensured with GitHub App authentication
    THEN that annotation is removed, other annotations are kept, and the old PAT is nowhere in the Secret.
    """
    lastApplied = "kubectl.kubernetes.io/last-applied-configuration"
    oldConfig = '{"stringData":{"password":"old-pat-in-annotation"}}'  # pragma: allowlist secret
    harness.seed(harness.repoSecret("custom-repo", REPO_URL, annotations={lastApplied: oldConfig, "note": "keep"}))
    result = harness.run(env=APP_ENV)
    assert result.returncode == 0, result.stdout + result.stderr
    secret = harness.secrets()["custom-repo"]
    assert secret["metadata"]["annotations"] == {"note": "keep"}
    assert "old-pat-in-annotation" not in str(secret)


def test_annotations_are_omitted_when_only_last_applied_existed(harness):
    """Test that an annotations map left empty is not written.

    GIVEN a matching Secret whose only annotation is last-applied-configuration
    WHEN the repository Secret is ensured
    THEN the Secret has no annotations.
    """
    harness.seed(harness.repoSecret("custom-repo", REPO_URL, annotations={"kubectl.kubernetes.io/last-applied-configuration": "{}"}))
    assert harness.run(env=PAT_ENV).returncode == 0
    assert "annotations" not in harness.secrets()["custom-repo"]["metadata"]


# --- Safety -----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("count", [2, 3])
def test_multiple_matches_fail_without_changes(harness, count):
    """Test that duplicates cause a safe failure.

    GIVEN two or three Secrets (in different spellings) for the same URL
    WHEN the repository Secret is ensured
    THEN it fails naming only the Secrets and the namespace, and nothing is written or deleted.
    """
    names = [f"dup-{i}" for i in range(count)]
    harness.seed(*[harness.repoSecret(n, REPO_URL + suffix) for n, suffix in zip(names, ["", ".git", "/"])])
    before = harness.secrets()
    result = harness.run(env=PAT_ENV)
    assert result.returncode == 1
    for name in names:
        assert name in result.stdout
    assert "openshift-gitops" in result.stdout
    assert harness.secrets() == before
    assert harness.writeCalls() == []
    assert not [c for c in harness.calls() if c.startswith("delete")]


def test_secret_values_are_never_printed_or_passed_on_command_lines(harness):
    """Test that credentials never reach output or the oc command lines.

    GIVEN a PAT and a GitHub App private key
    WHEN the repository Secret is created, reused and fails on duplicates
    THEN neither value appears in stdout, stderr or the recorded oc arguments.
    """
    outputs = [harness.run(env=PAT_ENV), harness.run(env=APP_ENV)]
    harness.seed(harness.repoSecret("dup", REPO_URL))
    outputs.append(harness.run(env=PAT_ENV))
    for result in outputs:
        text = result.stdout + result.stderr
        assert PAT not in text and "ZmFrZS1rZXk=" not in text and "old-password" not in text  # pragma: allowlist secret
    calls = "\n".join(harness.calls())
    assert PAT not in calls and "ZmFrZS1rZXk=" not in calls and harness.b64(PAT) not in calls  # pragma: allowlist secret


def test_conflicting_modification_fails_clearly(harness):
    """Test that a concurrent modification is reported.

    GIVEN the matching Secret changes between read and replace
    WHEN the repository Secret is ensured
    THEN it fails with a clear message and the Secret keeps its previous data.
    """
    harness.seed(harness.repoSecret("custom-repo", REPO_URL))
    result = harness.run(env={**PAT_ENV, "FAKE_OC_BUMP_ON_GET": "1"})
    assert result.returncode == 1
    assert "modified concurrently" in result.stdout
    assert harness.decoded("custom-repo")["password"] == "old-password"  # pragma: allowlist secret


def test_missing_jq_fails_clearly(harness, tmp_path):
    """Test that a missing jq is reported before any change.

    GIVEN jq is not on the PATH
    WHEN the repository Secret is ensured
    THEN it fails with a message naming jq and writes nothing.
    """
    emptyBin = tmp_path / "nojq"
    emptyBin.mkdir()
    for tool in ("bash", "mktemp", "rm", "tr", "cat"):
        found = shutil.which(tool)
        if found:
            (emptyBin / tool).symlink_to(found)
    result = harness.run(env=PAT_ENV, path=f"{emptyBin}:{harness.binDir}")
    assert result.returncode == 1
    assert "jq is required" in result.stdout
    assert harness.writeCalls() == []


def test_list_failure_fails_closed(harness):
    """Test that a failing lookup never leads to a create.

    GIVEN oc get secret fails
    WHEN the repository Secret is ensured
    THEN it fails and no Secret is created.
    """
    result = harness.run(env={**PAT_ENV, "FAKE_OC_FAIL_LIST": "1"})
    assert result.returncode == 1
    assert "Unable to list" in result.stdout
    assert harness.writeCalls() == []


def test_scratch_directory_is_removed(harness, tmp_path):
    """Test that no temporary Secret content is left behind.

    GIVEN successful and failing runs
    WHEN they finish
    THEN no mktemp directory remains.
    """
    harness.run(env=PAT_ENV)
    harness.seed(harness.repoSecret("dup", REPO_URL))
    harness.run(env=PAT_ENV)
    assert [p for p in tmp_path.iterdir() if p.name.startswith("tmp.")] == []


# --- Precedence and compatibility -------------------------------------------------------------------------------------


def test_github_app_takes_priority_over_pat(harness):
    """Test that GitHub App authentication wins over a PAT.

    GIVEN both a PAT and complete GitHub App settings
    WHEN the repository Secret is ensured
    THEN the Secret holds the GitHub App fields and no PAT fields.
    """
    result = harness.run(env={**APP_ENV, "APP_REPO_PAT": PAT})
    assert result.returncode == 0, result.stdout + result.stderr
    data = harness.decoded(DEFAULT_NAME)
    assert data["githubAppID"] == "123"
    assert data["githubAppPrivateKey"].strip() == FAKE_KEY
    assert "password" not in data and "username" not in data
    assert PAT not in result.stdout + result.stderr


def test_incomplete_github_app_settings_use_pat(harness):
    """Test that the template renders the PAT when the GitHub App settings are incomplete.

    The CLI rejects incomplete GitHub App credentials during option validation, so this is only a defensive template fallback.

    GIVEN a PAT and a GitHub App ID without Installation ID and private key
    WHEN the repository Secret is ensured
    THEN the Secret holds the PAT and no GitHub App fields.
    """
    result = harness.run(env={**PAT_ENV, "GITHUB_APP_ID": "123"})
    assert result.returncode == 0, result.stdout + result.stderr
    data = harness.decoded(DEFAULT_NAME)
    assert data["password"] == PAT
    assert not [k for k in data if k.startswith("githubApp")]


def test_step_six_uses_ensure_helper_not_unconditional_apply(harness):
    """Test that gitops_bootstrap() no longer applies the Secret template directly.

    GIVEN the gitops_bootstrap function file
    WHEN its repository Secret step is inspected
    THEN it calls gitops_bootstrap_ensure_repo_secret and never pipes secret-github.yaml.j2 to oc apply.
    """
    text = harness.function.read_text()
    assert "gitops_bootstrap_ensure_repo_secret || exit 1" in text
    assert "secret-github.yaml.j2 | oc apply" not in text
