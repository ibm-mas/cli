# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

"""Unit tests for GitHub repository authentication in ``mas gitops-bootstrap``.

The ArgoCD repository Secret template is rendered with Jinja2 and parsed as YAML.
The option validation of the bash function is exercised in a subprocess.  All
credentials used here are dummy values.
"""

import os
import subprocess
from pathlib import Path

import jinja2
import pytest
import yaml

MASCLI_DIR = Path(__file__).resolve().parents[4] / "image" / "cli" / "mascli"
SECRET_TEMPLATE = MASCLI_DIR / "templates" / "gitops" / "bootstrap" / "secret-github.yaml.j2"
ARGOCD_TEMPLATE = MASCLI_DIR / "templates" / "gitops" / "bootstrap" / "argocd.yaml.j2"
BOOTSTRAP_FUNCTION = MASCLI_DIR / "functions" / "gitops_bootstrap"

REPO_URL = "https://ghe.example.com/org/envs"
FAKE_KEY = "-----BEGIN RSA PRIVATE KEY-----\nZmFrZS1rZXk=\nbGluZS0y\n-----END RSA PRIVATE KEY-----"  # pragma: allowlist secret
FAKE_CA = "-----BEGIN CERTIFICATE-----\nZmFrZS1jZXJ0\n-----END CERTIFICATE-----"

BASE_VARS = {"ARGOCLUSTER_NAMESPACE": "openshift-gitops", "APP_REPO_URL": REPO_URL}
APP_VARS = {
    "GITHUB_APP_ID": "123",
    "GITHUB_APP_INSTALLATION_ID": "456",
    "GITHUB_APP_PRIVATE_KEY": FAKE_KEY,
}


def renderSecret(**variables) -> dict:
    """Render the repository Secret template and return it as a dict."""
    # Missing variables are lenient (like ``jinjanate --undefined``)
    template = jinja2.Template(SECRET_TEMPLATE.read_text())
    return yaml.safe_load(template.render(**BASE_VARS, **variables))


def runValidation(extraArgs=None, extraEnv=None):
    """Run gitops_bootstrap_noninteractive in bash and return the completed process."""
    env = {"PATH": os.environ["PATH"], "SM_AWS_REGION": "r", "SM_AWS_ACCESS_KEY_ID": "k", "SM_AWS_SECRET_ACCESS_KEY": "s"}
    env.update(extraEnv or {})
    args = ["-a", "acct", "--github-url", REPO_URL, "--github-revision", "master"] + (extraArgs or [])
    script = f'source "{BOOTSTRAP_FUNCTION}"; gitops_bootstrap_noninteractive "$@" && echo "CA_HOST=$GITHUB_CA_HOST"'
    return subprocess.run(["bash", "-c", script, "bash"] + args, env=env, capture_output=True, text=True)


def test_pat_secret_is_valid():
    """Test that PAT authentication renders a valid repository Secret.

    GIVEN a PAT and no GitHub App credentials
    WHEN the repository Secret is rendered
    THEN username/password are set, no GitHub App fields are present and the existing name and label are kept.
    """
    secret = renderSecret(APP_REPO_PAT="pat-value")
    assert secret["metadata"]["name"] == "ghe-pat-secret"
    assert secret["metadata"]["labels"] == {"argocd.argoproj.io/secret-type": "repository"}
    assert secret["stringData"]["username"] == "not-used"
    assert secret["stringData"]["password"] == "pat-value"
    assert secret["stringData"]["url"] == REPO_URL
    assert not [key for key in secret["stringData"] if key.startswith("githubApp")]


def test_github_app_secret_is_valid():
    """Test that GitHub App authentication renders a valid repository Secret.

    GIVEN GitHub App credentials and no PAT
    WHEN the repository Secret is rendered
    THEN the app fields are set, the multi-line private key is preserved and no username/password are present.
    """
    secret = renderSecret(**APP_VARS)
    data = secret["stringData"]
    assert data["githubAppID"] == "123"
    assert data["githubAppInstallationID"] == "456"
    assert data["githubAppPrivateKey"].strip() == FAKE_KEY
    assert "username" not in data
    assert "password" not in data


def test_github_app_takes_priority_over_pat():
    """Test that GitHub App authentication is used when both authentication methods are supplied.

    GIVEN a PAT and complete GitHub App credentials
    WHEN the repository Secret is rendered
    THEN only GitHub App authentication is rendered.
    """
    secret = renderSecret(APP_REPO_PAT="pat-value", **APP_VARS)
    assert secret["stringData"]["githubAppID"] == "123"
    assert "password" not in secret["stringData"]
    assert "username" not in secret["stringData"]


def test_pat_is_used_when_github_app_credentials_are_incomplete():
    """Test that the template renders the PAT when the GitHub App variables are incomplete.

    The CLI rejects incomplete GitHub App credentials during option validation, so this is only a defensive template fallback.

    GIVEN a PAT and a GitHub App ID without Installation ID and private key
    WHEN the repository Secret is rendered
    THEN only PAT authentication is rendered.
    """
    secret = renderSecret(APP_REPO_PAT="pat-value", GITHUB_APP_ID="123")
    assert secret["stringData"]["password"] == "pat-value"
    assert not [key for key in secret["stringData"] if key.startswith("githubApp")]


@pytest.mark.parametrize("variables", [{"APP_REPO_PAT": "pat-value"}, APP_VARS], ids=["pat", "github-app"])
def test_project_and_type_for_both_methods(variables):
    """Test that project and type are set for both authentication methods.

    GIVEN either authentication method
    WHEN the repository Secret is rendered
    THEN type is git, project is mas and the Secret is Opaque.
    """
    secret = renderSecret(**variables)
    assert secret["stringData"]["type"] == "git"
    assert secret["stringData"]["project"] == "mas"
    assert secret["type"] == "Opaque"


def test_enterprise_api_url_only_when_provided():
    """Test that the enterprise base URL is only rendered when provided.

    GIVEN GitHub App credentials with and without an enterprise API URL
    WHEN the repository Secret is rendered
    THEN githubAppEnterpriseBaseUrl is present only when the URL is provided.
    """
    assert "githubAppEnterpriseBaseUrl" not in renderSecret(**APP_VARS)["stringData"]
    secret = renderSecret(GITHUB_ENTERPRISE_API_URL="https://ghe.example.com/api/v3", **APP_VARS)
    assert secret["stringData"]["githubAppEnterpriseBaseUrl"] == "https://ghe.example.com/api/v3"


@pytest.mark.parametrize("variables", [{"APP_REPO_PAT": "pat-value"}, APP_VARS], ids=["pat", "github-app"])
def test_proxy_only_when_provided(variables):
    """Test that the proxy is only rendered when provided.

    GIVEN either authentication method with and without a proxy
    WHEN the repository Secret is rendered
    THEN the proxy field is present only when the proxy is provided.
    """
    assert "proxy" not in renderSecret(**variables)["stringData"]
    assert renderSecret(GITHUB_PROXY="http://proxy.example.com:3128", **variables)["stringData"]["proxy"] == "http://proxy.example.com:3128"


@pytest.mark.parametrize(
    "skip,expected",
    [(None, False), ("", False), ("false", False), ("true", True)],
)
def test_insecure_only_when_true(skip, expected):
    """Test that insecure TLS is only enabled by an explicit true.

    GIVEN different values for the skip server verification setting
    WHEN the repository Secret is rendered
    THEN insecure is "true" only for the value true.
    """
    variables = {} if skip is None else {"GITHUB_SKIP_SERVER_VERIFICATION": skip}
    data = renderSecret(**APP_VARS, **variables)["stringData"]
    assert (data.get("insecure") == "true") is expected


def test_github_app_private_key_not_used_as_ca_certificate():
    """Test that the private key and CA certificate are kept separate.

    GIVEN GitHub App credentials and a CA certificate
    WHEN the repository Secret and ArgoCD CR are rendered
    THEN the CA is only in the ArgoCD tls.initialCerts and the private key is only in the Secret.
    """
    secret = renderSecret(GITHUB_CA_CERT=FAKE_CA, **APP_VARS)
    assert "BEGIN CERTIFICATE" not in yaml.safe_dump(secret)
    argocd = yaml.safe_load(
        jinja2.Template(ARGOCD_TEMPLATE.read_text()).render(
            ARGOCLUSTER_NAMESPACE="openshift-gitops", CLI_VERSION="latest", GITHUB_CA_CERT=FAKE_CA, GITHUB_CA_HOST="ghe.example.com"
        )
    )
    assert argocd["spec"]["tls"]["initialCerts"]["ghe.example.com"].strip() == FAKE_CA
    assert "PRIVATE KEY" not in yaml.safe_dump(argocd)


def test_argocd_cr_unchanged_without_ca_certificate():
    """Test that the ArgoCD CR is unchanged when no CA certificate is supplied.

    GIVEN no CA certificate
    WHEN the ArgoCD CR is rendered
    THEN tls is the existing empty ca mapping and the repo section is intact.
    """
    argocd = yaml.safe_load(jinja2.Template(ARGOCD_TEMPLATE.read_text()).render(ARGOCLUSTER_NAMESPACE="openshift-gitops", CLI_VERSION="latest"))
    assert argocd["spec"]["tls"] == {"ca": {}}
    assert argocd["spec"]["repo"]["replicas"] == 3
    assert "env" not in argocd["spec"]["repo"]


def test_validation_pat_does_not_require_github_app():
    """Test that PAT authentication needs no GitHub App credentials.

    GIVEN only a PAT
    WHEN the options are validated
    THEN validation succeeds.
    """
    assert runValidation(["--github-pat", "pat-value"]).returncode == 0


def test_validation_github_app_succeeds_with_all_credentials():
    """Test that a complete GitHub App configuration validates.

    GIVEN all three GitHub App credentials supplied through options and environment variables
    WHEN the options are validated
    THEN validation succeeds in both cases.
    """
    args = ["--github-app-id", "1", "--github-app-installation-id", "2", "--github-app-private-key", FAKE_KEY]
    assert runValidation(args).returncode == 0
    env = {"GITHUB_APP_ID": "1", "GITHUB_APP_INSTALLATION_ID": "2", "GITHUB_APP_PRIVATE_KEY": FAKE_KEY}
    assert runValidation(extraEnv=env).returncode == 0


@pytest.mark.parametrize("missing", ["--github-app-id", "--github-app-installation-id"])
def test_validation_github_app_missing_credential(missing):
    """Test that a missing GitHub App ID or Installation ID is rejected clearly.

    GIVEN no PAT and one GitHub App credential missing
    WHEN the options are validated
    THEN validation fails with a message naming the required options and the missing credential.
    """
    values = {"--github-app-id": "1", "--github-app-installation-id": "2", "--github-app-private-key": FAKE_KEY}
    args = [item for key, value in values.items() if key != missing for item in (key, value)]
    result = runValidation(args)
    assert result.returncode == 1
    assert "--github-app-private-key" in result.stdout and f"Missing: {missing}" in result.stdout


def test_validation_github_app_missing_private_key():
    """Test that a missing private key is rejected clearly.

    GIVEN no PAT, an App ID and Installation ID, and no private key
    WHEN the options are validated
    THEN validation fails explaining the required credentials.
    """
    result = runValidation(["--github-app-id", "1", "--github-app-installation-id", "2"])
    assert result.returncode == 1
    assert "--github-app-private-key" in result.stdout


def test_validation_no_authentication():
    """Test that supplying neither PAT nor GitHub App credentials is rejected.

    GIVEN no authentication options
    WHEN the options are validated
    THEN validation fails.
    """
    assert runValidation().returncode == 1


def test_validation_private_key_must_be_pem_content_and_not_logged():
    """Test that the private key must be PEM content and is never echoed.

    GIVEN a private key value that is a file path
    WHEN the options are validated
    THEN validation fails without printing the value.
    """
    result = runValidation(["--github-app-id", "1", "--github-app-installation-id", "2", "--github-app-private-key", "/tmp/secret-key-path.pem"])
    assert result.returncode == 1
    assert "PEM content" in result.stdout
    assert "GITHUB_APP_PRIVATE_KEY_PATH" not in result.stdout
    assert "secret-key-path" not in result.stdout + result.stderr


@pytest.mark.parametrize("value,rc", [("true", 0), ("false", 0), ("yes", 1), ("TRUE", 1)])
def test_validation_skip_server_verification_values(value, rc):
    """Test that the skip server verification value must be true or false.

    GIVEN different skip server verification values
    WHEN the options are validated
    THEN only true and false are accepted.
    """
    assert runValidation(["--github-pat", "p", "--github-skip-server-verification", value]).returncode == rc


def test_skip_server_verification_does_not_change_authentication():
    """Test that skipping TLS verification is independent of the authentication choice.

    GIVEN complete GitHub App credentials, a PAT and skip server verification set to true
    WHEN the options are validated
    THEN validation succeeds and the value is kept for the repository Secret.
    """
    args = ["--github-app-id", "1", "--github-app-installation-id", "2", "--github-app-private-key", FAKE_KEY, "--github-pat", "p"]
    result = runValidation(args + ["--github-skip-server-verification", "true"])
    assert result.returncode == 0
    secret = renderSecret(GITHUB_SKIP_SERVER_VERIFICATION="true", **APP_VARS)
    assert secret["stringData"]["insecure"] == "true"
    assert "githubAppID" in secret["stringData"]


def test_validation_ca_certificate():
    """Test CA certificate validation and host derivation.

    GIVEN a PEM CA certificate, and a value that is not a certificate
    WHEN the options are validated
    THEN the host is derived from the repository URL for the certificate and the other value is rejected.
    """
    ok = runValidation(["--github-pat", "p", "--github-ca-cert", FAKE_CA])
    assert ok.returncode == 0
    assert "CA_HOST=ghe.example.com" in ok.stdout
    assert runValidation(["--github-pat", "p", "--github-ca-cert", "/tmp/ca.pem"]).returncode == 1
    assert "CA_HOST=\n" in runValidation(["--github-pat", "p"]).stdout + "\n"


def test_help_documents_options():
    """Test that the help output documents all GitHub options.

    GIVEN the bootstrap function
    WHEN the help source is inspected
    THEN every GitHub option is documented.
    """
    text = BOOTSTRAP_FUNCTION.read_text()
    for option in [
        "--github-pat",
        "--github-app-id",
        "--github-app-installation-id",
        "--github-app-private-key",
        "--github-enterprise-api-url",
        "--github-proxy",
        "--github-skip-server-verification",
        "--github-ca-cert",
    ]:
        assert text.count(option) >= 2, option
    assert "GITHUB_APP_PRIVATE_KEY_PATH" not in text
