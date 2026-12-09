# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

"""Unit tests for GitHub App authentication in the Tekton gitops-bootstrap task and pipelines.

The Task step script is executed with ``/bin/sh`` using the environment Tekton would derive from the
Task parameters.  ``oc`` and ``yq`` are stubbed, and ``mas`` is replaced by a stub that records its
arguments and then runs the real ``gitops_bootstrap_noninteractive`` option handling of the CLI, so the
authentication selection of the CLI is reused.  The GitHub App private key is supplied as the
``GITHUB_APP_PRIVATE_KEY`` environment variable (as the ``secure-properties`` Secret would).  Only dummy
credentials are used and no key material is ever printed.
"""

import json
import os
import re
import stat
import subprocess
import textwrap
from pathlib import Path
from typing import Dict, List, Optional

import jinja2
import pytest
import yaml
from jsonschema import Draft4Validator

ROOT_DIR = Path(__file__).resolve().parents[4]
TEKTON_DIR = ROOT_DIR / "tekton"
TASK_TEMPLATE = TEKTON_DIR / "src" / "tasks" / "gitops" / "gitops-bootstrap.yml.j2"
PIPELINE_TEMPLATE = TEKTON_DIR / "src" / "pipelines" / "gitops" / "gitops-provision-bootstrap-cluster.yml.j2"
PARAMS_DIR = TEKTON_DIR / "src" / "params"
SCHEMAS_DIR = TEKTON_DIR / "schemas"
MASCLI_DIR = ROOT_DIR / "image" / "cli" / "mascli"
BOOTSTRAP_FUNCTION = MASCLI_DIR / "functions" / "gitops_bootstrap"
SECRET_TEMPLATE = MASCLI_DIR / "templates" / "gitops" / "bootstrap" / "secret-github.yaml.j2"

REPO_URL = "https://ghe.example.com/org/envs"
KEY_BODY = "RkFLRS1LRVktQk9EWS1MSU5FLU9ORQ==\nRkFLRS1LRVktQk9EWS1MSU5FLVRXTw=="
FAKE_KEY = f"-----BEGIN RSA PRIVATE KEY-----\n{KEY_BODY}\n-----END RSA PRIVATE KEY-----\n"  # pragma: allowlist secret
KEY_MARKERS = ["RkFLRS1LRVktQk9EWS1MSU5FLU9ORQ", "RkFLRS1LRVktQk9EWS1MSU5FLVRXTw"]
FAKE_CA = "-----BEGIN CERTIFICATE-----\nZmFrZS1jZXJ0\n-----END CERTIFICATE-----"
PAT = "ghp_dummy_pat_value"

BASE_PARAMS = {
    "cluster_name": "cluster1",
    "account_id": "acct",
    "avp_type": "aws",
    "avp_aws_secret_region": "us-east-2",
    "avp_aws_secret_key": "sm-secret",
    "avp_aws_access_key": "sm-access",
    "github_url": REPO_URL,
    "github_revision": "master",
    "app_revision": "main",
    "cli_version": "latest",
}
APP_PARAMS = {"github_app_id": "123", "github_app_installation_id": "456"}

STUB_OC = '#!/bin/sh\n[ "$1" = "whoami" ] && echo stub-context\nexit 0\n'
STUB_YQ = "#!/bin/sh\necho stub\n"
STUB_MAS = textwrap.dedent("""\
    #!/bin/bash
    [ "$1" = "gitops-bootstrap" ] && shift
    printf '%s\\0' "$@" > "$ARGS_FILE"
    source "$BOOTSTRAP_FUNCTION"
    gitops_bootstrap_noninteractive "$@" || exit 1
    {
      for name in GITHUB_AUTH_METHOD APP_REPO_URL APP_REPO_PAT GITHUB_APP_ID GITHUB_APP_INSTALLATION_ID GITHUB_APP_PRIVATE_KEY GITHUB_ENTERPRISE_API_URL \\
          GITHUB_PROXY GITHUB_CA_CERT GITHUB_CA_HOST GITHUB_SKIP_SERVER_VERIFICATION; do
        printf '%s\\0%s\\0' "$name" "${!name}"
      done
    } > "$DUMP_FILE"
    """)


def loadTask() -> dict:
    """Load the Task template (it contains no Jinja constructs)."""
    return yaml.safe_load(TASK_TEMPLATE.read_text())


def renderPipeline(afterDeprovision: bool) -> dict:
    """Render the bootstrap pipeline template with the same lookup function the Ansible playbook provides."""

    def lookup(kind, path):
        return jinja2.Template(Path(path).read_text()).render()

    template = jinja2.Template(PIPELINE_TEMPLATE.read_text())
    template.globals["lookup"] = lookup
    return yaml.safe_load(template.render(params_src_dir=str(PARAMS_DIR), wait_for_deprovision=afterDeprovision))


def schemaErrors(resource: dict) -> List[str]:
    """Validate a Tekton resource against the project's JSON schema and return the error messages."""
    schema = json.loads((SCHEMAS_DIR / f"v1_{resource['kind']}.json").read_text())
    return [error.message for error in Draft4Validator(schema).iter_errors(resource)]


def paramDefaults(task: dict) -> Dict[str, str]:
    """Return the default value of every Task parameter, using an empty string when there is no default."""
    return {param["name"]: param.get("default", "") for param in task["spec"]["params"]}


def substitute(text: str, params: Dict[str, str]) -> str:
    """Replace Tekton $(params.x) references the way the controller would."""
    return re.sub(r"\$\(params\.([A-Za-z0-9_.-]+)\)", lambda match: params[match.group(1)], text)


def writeStub(directory: Path, name: str, content: str):
    """Write an executable stub script."""
    path = directory / name
    path.write_text(content)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def splitNul(path: Path) -> List[str]:
    """Read a NUL separated file into a list of strings."""
    return path.read_bytes().decode().split("\0")[:-1]


class RunResult:
    """Outcome of running the Task step script."""

    def __init__(self, process, args: Optional[List[str]], dump: Optional[Dict[str, str]]):
        self.process = process
        self.args = args
        self.dump = dump

    @property
    def output(self) -> str:
        return self.process.stdout + self.process.stderr

    def pair(self, flag: str) -> Optional[str]:
        """Return the value following a flag in the recorded mas arguments, or None when the flag is absent."""
        if self.args is None or flag not in self.args:
            return None
        return self.args[self.args.index(flag) + 1]


def runTask(tmp_path: Path, params: Optional[dict] = None, keyContent: Optional[str] = None) -> RunResult:
    """Execute the Task step script in a sandbox and return the recorded result."""
    task = loadTask()
    values = {**paramDefaults(task), **BASE_PARAMS, **(params or {})}

    tmp_path.mkdir(parents=True, exist_ok=True)
    binDir = tmp_path / "bin"
    binDir.mkdir()
    writeStub(binDir, "oc", STUB_OC)
    writeStub(binDir, "yq", STUB_YQ)
    writeStub(binDir, "mas", STUB_MAS)

    env = {"PATH": f"{binDir}:{os.environ['PATH']}", "HOME": str(tmp_path)}
    for variable in task["spec"]["stepTemplate"]["env"]:
        env[variable["name"]] = substitute(variable["value"], values)
    # GITHUB_APP_PRIVATE_KEY stands in for the value injected through the secure-properties Secret
    if keyContent is not None:
        env["GITHUB_APP_PRIVATE_KEY"] = keyContent
    argsFile, dumpFile = tmp_path / "args.bin", tmp_path / "dump.bin"
    env.update({"ARGS_FILE": str(argsFile), "DUMP_FILE": str(dumpFile), "BOOTSTRAP_FUNCTION": str(BOOTSTRAP_FUNCTION)})

    script = substitute(task["spec"]["steps"][0]["args"][0], values)
    process = subprocess.run(["/bin/sh", "-c", script], env=env, capture_output=True, text=True, cwd=tmp_path)

    args = splitNul(argsFile) if argsFile.exists() else None
    dump = None
    if dumpFile.exists():
        items = splitNul(dumpFile)
        dump = dict(zip(items[::2], items[1::2]))
    return RunResult(process, args, dump)


def renderRepositorySecret(dump: Dict[str, str]) -> dict:
    """Render the ArgoCD repository Secret from the variables loaded by the CLI."""
    variables = {key: value for key, value in dump.items() if key != "GITHUB_AUTH_METHOD"}
    template = jinja2.Template(SECRET_TEMPLATE.read_text())
    return yaml.safe_load(template.render(ARGOCLUSTER_NAMESPACE="openshift-gitops", **variables))


def assertNoKeyLeak(result: RunResult):
    """Assert that no private key material appears in the output of a run."""
    assert "BEGIN RSA PRIVATE KEY" not in result.output  # pragma: allowlist secret
    for marker in KEY_MARKERS:
        assert marker not in result.output


# ----------------------------------------------------------------------------------------------------------------------
# Authentication selection
# ----------------------------------------------------------------------------------------------------------------------
def test_pat_only_authentication(tmp_path):
    """Test that a PAT-only invocation keeps working without any GitHub App configuration.

    GIVEN only a PAT and no private key
    WHEN the Task step script runs
    THEN mas receives --github-pat, no GitHub App flags and the Secret uses username/password.
    """
    result = runTask(tmp_path, {"github_pat": PAT})
    assert result.process.returncode == 0, result.output
    assert result.pair("--github-pat") == PAT
    assert not [arg for arg in result.args if arg.startswith("--github-app")]
    secret = renderRepositorySecret(result.dump)
    assert secret["stringData"]["password"] == PAT
    assert secret["stringData"]["username"] == "not-used"
    assert "githubAppID" not in secret["stringData"]
    assert PAT not in result.output


def test_github_app_only_authentication(tmp_path):
    """Test GitHub App authentication when no PAT is supplied.

    GIVEN App ID, Installation ID and a private key in the environment, and an empty PAT
    WHEN the Task step script runs
    THEN no --github-pat is passed, the key is read by the CLI from the environment and the Secret holds the key contents.
    """
    result = runTask(tmp_path, {**APP_PARAMS, "github_enterprise_api_url": "https://ghe.example.com/api/v3"}, FAKE_KEY)
    assert result.process.returncode == 0, result.output
    assert "--github-pat" not in result.args
    assert result.pair("--github-app-id") == "123"
    assert result.pair("--github-app-installation-id") == "456"
    assert "--github-app-private-key" not in result.args
    secret = renderRepositorySecret(result.dump)
    data = secret["stringData"]
    assert data["githubAppID"] == "123"
    assert data["githubAppInstallationID"] == "456"
    assert data["githubAppEnterpriseBaseUrl"] == "https://ghe.example.com/api/v3"
    assert data["githubAppPrivateKey"].strip() == FAKE_KEY.strip()
    assert "password" not in data
    assert result.dump["GITHUB_AUTH_METHOD"] == "github-app"
    assertNoKeyLeak(result)


def test_github_app_takes_priority_over_pat(tmp_path):
    """Test that the GitHub App wins when both authentication methods are supplied.

    GIVEN a PAT together with complete GitHub App credentials
    WHEN the Task step script runs
    THEN the CLI selects the GitHub App and the Secret holds the App fields and no PAT.
    """
    result = runTask(tmp_path, {**APP_PARAMS, "github_pat": PAT}, FAKE_KEY)
    assert result.process.returncode == 0, result.output
    assert result.dump["GITHUB_AUTH_METHOD"] == "github-app"
    assert result.pair("--github-app-id") == "123"
    secret = renderRepositorySecret(result.dump)
    assert secret["stringData"]["githubAppID"] == "123"
    assert "password" not in secret["stringData"]
    assert PAT not in result.output


@pytest.mark.parametrize(
    "params, key",
    [
        ({"github_app_id": "123"}, None),
        ({"github_app_installation_id": "456"}, None),
        (APP_PARAMS, None),
        ({"github_app_id": "123"}, FAKE_KEY),
        ({"github_app_installation_id": "456"}, FAKE_KEY),
    ],
    ids=["id-only", "installation-only", "no-key", "id-and-key", "installation-and-key"],
)
def test_incomplete_app_credentials_are_rejected_even_with_pat(tmp_path, params, key):
    """Test that incomplete GitHub App credentials fail even when a PAT is present.

    GIVEN a PAT and an App ID and/or Installation ID without all three App credentials
    WHEN the Task step script runs
    THEN the CLI rejects the run, does not fall back to the PAT and leaks neither the PAT nor the key.
    """
    result = runTask(tmp_path, {**params, "github_pat": PAT}, key)
    assert result.process.returncode == 1
    assert "GitHub App credentials are incomplete" in result.output
    assert result.dump is None
    assert PAT not in result.output
    assertNoKeyLeak(result)


def test_private_key_from_shared_secret_does_not_block_pat(tmp_path):
    """Test that a private key in a shared secure-properties Secret does not block a PAT-only run.

    GIVEN GITHUB_APP_PRIVATE_KEY injected by secure-properties, a PAT and no App ID or Installation ID
    WHEN the Task step script runs
    THEN the CLI selects the PAT and renders it into the Secret.
    """
    result = runTask(tmp_path, {"github_pat": PAT}, FAKE_KEY)
    assert result.process.returncode == 0, result.output
    assert result.dump["GITHUB_AUTH_METHOD"] == "pat"
    assert "password" in renderRepositorySecret(result.dump)["stringData"]
    assertNoKeyLeak(result)


def test_empty_pat_does_not_swallow_following_arguments(tmp_path):
    """Test the regression of the unquoted empty --github-pat argument.

    GIVEN an empty PAT with GitHub App credentials
    WHEN the Task step script runs
    THEN --github-revision keeps its value and is not consumed as the PAT value.
    """
    result = runTask(tmp_path, APP_PARAMS, FAKE_KEY)
    assert result.process.returncode == 0, result.output
    assert result.pair("--github-revision") == "master"
    assert result.pair("--github-url") == REPO_URL
    assert result.dump["APP_REPO_PAT"] == ""
    assert result.dump["APP_REPO_URL"] == REPO_URL


def test_values_containing_spaces_are_preserved(tmp_path):
    """Test that values with spaces and shell metacharacters reach mas as single arguments.

    GIVEN parameter values containing spaces, quotes and globbing characters
    WHEN the Task step script runs
    THEN every value arrives unchanged as exactly one argument.
    """
    params = {"account_id": "my account", "avp_aws_secret_key": "key with 'quote' and *", "github_pat": "pat with space"}
    result = runTask(tmp_path, params)
    assert result.process.returncode == 0, result.output
    assert result.pair("--account-id") == "my account"
    assert result.pair("--sm-aws-secret-key") == "key with 'quote' and *"
    assert result.pair("--github-pat") == "pat with space"


# ----------------------------------------------------------------------------------------------------------------------
# Missing and invalid credentials
# ----------------------------------------------------------------------------------------------------------------------
def test_no_authentication_is_rejected(tmp_path):
    """Test that a run without any credentials fails.

    GIVEN neither a PAT nor GitHub App credentials
    WHEN the Task step script runs
    THEN the CLI rejects the invocation with a non-zero exit code.
    """
    result = runTask(tmp_path)
    assert result.process.returncode != 0
    assert "--github-app-private-key" in result.output
    assert result.dump is None


@pytest.mark.parametrize("params", [{"github_app_installation_id": "456"}, {"github_app_id": "123"}], ids=["missing-app-id", "missing-installation-id"])
def test_missing_app_id_or_installation_id_is_rejected(tmp_path, params):
    """Test that incomplete GitHub App credentials fail even if a private key exists.

    GIVEN only one of the App ID and the Installation ID, and a valid key file
    WHEN the Task step script runs
    THEN the run fails and the key is not leaked.
    """
    result = runTask(tmp_path, params, FAKE_KEY)
    assert result.process.returncode != 0
    assert "--github-app-private-key" in result.output
    assertNoKeyLeak(result)


def test_missing_private_key_is_rejected(tmp_path):
    """Test the failure when the private key is not provided.

    GIVEN App ID and Installation ID but no GITHUB_APP_PRIVATE_KEY and no PAT
    WHEN the Task step script runs
    THEN the CLI rejects the invocation and no Secret variables are loaded.
    """
    result = runTask(tmp_path, APP_PARAMS)
    assert result.process.returncode == 1
    assert "--github-app-private-key" in result.output
    assert result.dump is None


def test_empty_private_key_is_rejected(tmp_path):
    """Test that an empty private key is treated as missing.

    GIVEN an empty GITHUB_APP_PRIVATE_KEY
    WHEN the Task step script runs
    THEN the CLI rejects the invocation.
    """
    result = runTask(tmp_path, APP_PARAMS, "")
    assert result.process.returncode == 1
    assert result.dump is None


def test_invalid_private_key_is_rejected_without_leaking(tmp_path):
    """Test that a value which is not a PEM private key is rejected by the CLI.

    GIVEN a private key with arbitrary content
    WHEN the Task step script runs
    THEN the CLI fails without printing the content.
    """
    result = runTask(tmp_path, APP_PARAMS, "super-secret-garbage-content\nsecond-line\n")
    assert result.process.returncode != 0
    assert "must contain the PEM content of the private key" in result.output
    assert "super-secret-garbage-content" not in result.output
    assert result.dump is None


# ----------------------------------------------------------------------------------------------------------------------
# Proxy, CA and TLS
# ----------------------------------------------------------------------------------------------------------------------
def test_proxy_is_passed_and_rendered(tmp_path):
    """Test that the proxy is passed for both authentication methods.

    GIVEN a proxy URL
    WHEN the Task step script runs with a PAT and with GitHub App credentials
    THEN --github-proxy is passed and the Secret contains proxy.
    """
    for params, key in [({"github_pat": PAT}, None), (APP_PARAMS, FAKE_KEY)]:
        result = runTask(tmp_path / ("pat" if key is None else "app"), {**params, "github_proxy": "http://proxy.example.com:3128"}, key)
        assert result.process.returncode == 0, result.output
        assert result.pair("--github-proxy") == "http://proxy.example.com:3128"
        assert renderRepositorySecret(result.dump)["stringData"]["proxy"] == "http://proxy.example.com:3128"


def test_no_proxy_by_default(tmp_path):
    """Test that no proxy is configured unless requested.

    GIVEN no proxy parameter
    WHEN the Task step script runs
    THEN neither the argument nor the Secret field is present.
    """
    result = runTask(tmp_path, {"github_pat": PAT})
    assert "--github-proxy" not in result.args
    assert "proxy" not in renderRepositorySecret(result.dump)["stringData"]


def test_ca_certificate_is_passed_with_host(tmp_path):
    """Test that the CA certificate is handed to the CLI and trusted for the repository host.

    GIVEN a CA certificate PEM parameter
    WHEN the Task step script runs
    THEN the CLI receives the certificate content and derives the GitHub host from the repository URL.
    """
    result = runTask(tmp_path, {"github_pat": PAT, "github_ca_cert": FAKE_CA})
    assert result.process.returncode == 0, result.output
    assert result.pair("--github-ca-cert") == FAKE_CA
    assert result.dump["GITHUB_CA_HOST"] == "ghe.example.com"


def test_invalid_ca_certificate_is_rejected(tmp_path):
    """Test that a CA parameter which is not PEM certificate content fails.

    GIVEN a CA parameter containing a file path
    WHEN the Task step script runs
    THEN the CLI rejects it.
    """
    result = runTask(tmp_path, {"github_pat": PAT, "github_ca_cert": "/etc/ssl/ca.pem"})
    assert result.process.returncode != 0
    assert "GITHUB_CA_CERT must contain PEM encoded certificate content" in result.output


def test_tls_verification_defaults_to_enabled(tmp_path):
    """Test that TLS verification stays enabled by default.

    GIVEN no skip-verification parameter
    WHEN the Task step script runs
    THEN the value false is passed and the Secret has no insecure field.
    """
    result = runTask(tmp_path, {"github_pat": PAT})
    assert result.pair("--github-skip-server-verification") == "false"
    assert "insecure" not in renderRepositorySecret(result.dump)["stringData"]


def test_skip_server_verification_true(tmp_path):
    """Test that skipping TLS verification is propagated to the Secret.

    GIVEN github_skip_server_verification is true
    WHEN the Task step script runs
    THEN the Secret contains insecure "true".
    """
    result = runTask(tmp_path, {"github_pat": PAT, "github_skip_server_verification": "true"})
    assert result.process.returncode == 0, result.output
    assert renderRepositorySecret(result.dump)["stringData"]["insecure"] == "true"


def test_invalid_skip_server_verification_is_rejected(tmp_path):
    """Test that a value other than true or false fails.

    GIVEN github_skip_server_verification is maybe
    WHEN the Task step script runs
    THEN the CLI rejects it.
    """
    result = runTask(tmp_path, {"github_pat": PAT, "github_skip_server_verification": "maybe"})
    assert result.process.returncode != 0
    assert "GITHUB_SKIP_SERVER_VERIFICATION must be true or false" in result.output


# ----------------------------------------------------------------------------------------------------------------------
# ArgoCD repository Secret
# ----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("useApp", [False, True], ids=["pat", "github-app"])
def test_repository_secret_fields_and_label(tmp_path, useApp):
    """Test the generated ArgoCD repository Secret for both authentication methods.

    GIVEN a successful run with either authentication method
    WHEN the Secret is rendered from the loaded variables
    THEN it has the repository label, type git, project mas and the repository URL.
    """
    result = runTask(tmp_path, APP_PARAMS if useApp else {"github_pat": PAT}, FAKE_KEY if useApp else None)
    secret = renderRepositorySecret(result.dump)
    assert secret["kind"] == "Secret"
    assert secret["metadata"]["labels"] == {"argocd.argoproj.io/secret-type": "repository"}
    assert secret["stringData"]["type"] == "git"
    assert secret["stringData"]["project"] == "mas"
    assert secret["stringData"]["url"] == REPO_URL


# ----------------------------------------------------------------------------------------------------------------------
# Secret handling in the Task definition
# ----------------------------------------------------------------------------------------------------------------------
def test_no_private_key_secret_volume_or_path():
    """Test that the Task has no private key Secret volume, mount, path variable or Secret parameter.

    GIVEN the Task definition
    WHEN volumes, mounts, environment variables and parameters are inspected
    THEN none of them refers to a private key file or Kubernetes Secret.
    """
    task = loadTask()
    spec = task["spec"]
    assert "volumes" not in spec
    assert "volumeMounts" not in spec["steps"][0]
    names = [variable["name"] for variable in spec["stepTemplate"]["env"]]
    assert not [name for name in names if "PRIVATE_KEY" in name]
    assert "private_key" not in " ".join(param["name"] for param in spec["params"])
    assert "private-key.pem" not in yaml.dump(task)


def test_private_key_is_read_from_secure_properties():
    """Test that the private key is injected as GITHUB_APP_PRIVATE_KEY through secure-properties.

    GIVEN the Task definition
    WHEN envFrom is inspected
    THEN the optional secure-properties Secret is the only source and PAT-only runs do not require it.
    """
    envFrom = loadTask()["spec"]["stepTemplate"]["envFrom"]
    assert envFrom == [{"secretRef": {"name": "secure-properties", "optional": True}}]


def test_no_private_key_in_params_env_or_arguments(tmp_path):
    """Test that the private key cannot be passed through parameters, explicit environment variables or arguments.

    GIVEN the Task, both pipelines and a run with a private key
    WHEN parameters, environment variables, arguments and logs are inspected
    THEN none carries key contents and no parameter can carry a key.
    """
    task = loadTask()
    pipelines = [renderPipeline(False), renderPipeline(True)]
    names = [param["name"] for param in task["spec"]["params"]] + [param["name"] for pipeline in pipelines for param in pipeline["spec"]["params"]]
    assert [name for name in names if "private_key" in name] == []
    assert "GITHUB_APP_PRIVATE_KEY" not in [variable["name"] for variable in task["spec"]["stepTemplate"]["env"]]

    result = runTask(tmp_path, APP_PARAMS, FAKE_KEY)
    assert result.process.returncode == 0, result.output
    assert "--github-app-private-key" not in result.args
    assert not [arg for arg in result.args if "PRIVATE KEY" in arg]
    assertNoKeyLeak(result)
    assert "BEGIN" not in yaml.dump(task) + yaml.dump(pipelines)


# ----------------------------------------------------------------------------------------------------------------------
# Pipelines
# ----------------------------------------------------------------------------------------------------------------------
NEW_PARAMS = [
    "github_app_id",
    "github_app_installation_id",
    "github_enterprise_api_url",
    "github_proxy",
    "github_ca_cert",
    "github_skip_server_verification",
]


@pytest.mark.parametrize("afterDeprovision", [False, True], ids=["normal", "after-deprovision"])
def test_pipeline_passes_github_app_parameters(afterDeprovision):
    """Test that both generated pipelines declare and forward the GitHub App parameters.

    GIVEN the rendered normal or after-deprovision pipeline
    WHEN the gitops-bootstrap task is inspected
    THEN every new parameter is declared with a default and forwarded, github_pat is unchanged and there is no private key Secret parameter.
    """
    pipeline = renderPipeline(afterDeprovision)
    assert pipeline["metadata"]["name"] == (
        "gitops-provision-bootstrap-cluster-after-deprovision" if afterDeprovision else "gitops-provision-bootstrap-cluster"
    )
    declared = {param["name"]: param for param in pipeline["spec"]["params"]}
    bootstrap = next(task for task in pipeline["spec"]["tasks"] if task["name"] == "gitops-bootstrap")
    passed = {param["name"]: param["value"] for param in bootstrap["params"]}
    for name in NEW_PARAMS:
        assert "default" in declared[name], name
        assert passed[name] == f"$(params.{name})"
    assert "github_app_private_key_secret" not in declared and "github_app_private_key_secret" not in passed
    assert declared["github_skip_server_verification"]["default"] == "false"
    assert declared["github_pat"]["default"] == ""
    assert passed["github_pat"] == "$(params.github_pat)"


@pytest.mark.parametrize("afterDeprovision", [False, True], ids=["normal", "after-deprovision"])
def test_existing_pat_pipeline_runs_remain_compatible(afterDeprovision):
    """Test that PipelineRuns written before this change are still valid.

    GIVEN the rendered pipeline and Task
    WHEN required parameters (without defaults) are compared
    THEN the Task parameters are all provided by the pipeline and the new pipeline parameters are all optional.
    """
    pipeline = renderPipeline(afterDeprovision)
    task = loadTask()
    bootstrap = next(entry for entry in pipeline["spec"]["tasks"] if entry["name"] == "gitops-bootstrap")
    passed = {param["name"] for param in bootstrap["params"]}
    required = {param["name"] for param in task["spec"]["params"] if "default" not in param}
    assert required <= passed
    assert {param["name"] for param in pipeline["spec"]["params"] if "default" not in param}.isdisjoint(NEW_PARAMS)
    assert passed <= {param["name"] for param in task["spec"]["params"]}


@pytest.mark.parametrize("afterDeprovision", [False, True], ids=["normal", "after-deprovision"])
def test_rendered_resources_match_tekton_schema(afterDeprovision):
    """Test the complete rendered Task and Pipeline against the Tekton JSON schemas.

    GIVEN the Task and the rendered pipeline
    WHEN they are validated with the project's schemas
    THEN no schema errors are reported.
    """
    assert schemaErrors(loadTask()) == []
    assert schemaErrors(renderPipeline(afterDeprovision)) == []
