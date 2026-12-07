GitOps Bootstrap
===============================================================================

Usage
-------------------------------------------------------------------------------
Usage information can be obtained using `mas gitops-bootstrap --help`.

`mas gitops-bootstrap` installs the OpenShift GitOps operator, configures ArgoCD, and registers the Git repository that holds your ArgoCD applications. ArgoCD can authenticate to that repository with either a **Personal Access Token (PAT)** or a **GitHub App**. Both the CLI and the [Tekton pipeline](#tekton-pipeline) support both methods.


Repository authentication
-------------------------------------------------------------------------------
| Method     | Selected when                    | Required options                                                                 |
|------------|----------------------------------|----------------------------------------------------------------------------------|
| PAT        | `--github-pat` is supplied       | `--github-pat`                                                                   |
| GitHub App | no PAT is supplied               | `--github-app-id`, `--github-app-installation-id` and a private key (see below)  |

If both are supplied the PAT is used. Existing PAT-based invocations are unchanged.

The repository Secret is always created with `type: git` and `project: mas`.

| Option / environment variable                                          | Description                                                                                         |
|------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------|
| `--github-url` / `APP_REPO_URL`                                        | Repository URL                                                                                      |
| `--github-revision` / `APP_REPO_REVISION`                              | Branch or tag                                                                                       |
| `--github-pat` / `APP_REPO_PAT`                                        | Personal Access Token                                                                               |
| `--github-app-id` / `GITHUB_APP_ID`                                    | GitHub App ID                                                                                       |
| `--github-app-installation-id` / `GITHUB_APP_INSTALLATION_ID`          | GitHub App Installation ID                                                                          |
| `--github-app-private-key` / `GITHUB_APP_PRIVATE_KEY`                  | Private key PEM **content** (never a file path). Optional, see below                                |
| `GITHUB_APP_PRIVATE_KEY_PATH`                                          | Path to the private key PEM file (environment variable only)                                        |
| `--github-enterprise-api-url` / `GITHUB_ENTERPRISE_API_URL`            | GitHub Enterprise API base URL, e.g. `https://github.ibm.com/api/v3`. Optional                      |
| `--github-proxy` / `GITHUB_PROXY`                                      | Proxy URL used by ArgoCD for the repository. Optional                                               |
| `--github-skip-server-verification` / `GITHUB_SKIP_SERVER_VERIFICATION`| `true` or `false` (default `false`). Optional                                                       |
| `--github-ca-cert` / `GITHUB_CA_CERT`                                  | CA certificate PEM content for the GitHub host. Optional, separate from the private key             |


GitHub App private key
-------------------------------------------------------------------------------
The private key is a secret. Keep it in a file **outside of any Git repository** and let the CLI read it, rather than pasting it on the command line (where it would be visible in shell history and the process list).

The CLI resolves the key in this order:

1. `--github-app-private-key` / `GITHUB_APP_PRIVATE_KEY` (PEM content), when set.
2. The file named by the `GITHUB_APP_PRIVATE_KEY_PATH` environment variable, when set.
3. The default file: `/Users/chinmaypandey/Documents/Private key/github-app-private-key.pem`. This is a fixed path defined in the `gitops_bootstrap` function (`GITHUB_APP_PRIVATE_KEY_DEFAULT_PATH`), so on any other machine or user account set `GITHUB_APP_PRIVATE_KEY_PATH`.

The file **contents** are placed in the `githubAppPrivateKey` field of the ArgoCD repository Secret, never the path. Paths may contain spaces (the default path does); always quote them in your shell.

### Setup

```bash
# 1. Create a private directory outside any Git repository (note the quotes: the name contains a space)
mkdir -p "$HOME/Documents/Private key"
chmod 700 "$HOME/Documents/Private key"

# 2. Place the key downloaded from the GitHub App settings page there
mv ~/Downloads/<downloaded-key>.pem "$HOME/Documents/Private key/github-app-private-key.pem"
chmod 600 "$HOME/Documents/Private key/github-app-private-key.pem"
```

The key file should have permissions `600` and the directory that contains it `700`. The CLI prints a warning (without the key) when the permissions are wider than that, and stops with an error when the file is missing, is not a regular file, is not readable, is inside a Git repository, or does not contain an unencrypted PEM private key (PKCS#8, RSA or EC; encrypted keys are not supported).

### Usage

```bash
# Default key location
mas gitops-bootstrap \
  --account-id <account> \
  --sm-aws-secret-region <region> --sm-aws-secret-key <key> --sm-aws-access-key <key> \
  --github-url https://github.ibm.com/<org>/<repo> \
  --github-revision <branch> \
  --github-app-id <app id> \
  --github-app-installation-id <installation id> \
  --github-enterprise-api-url https://github.ibm.com/api/v3

# Custom key location
export GITHUB_APP_PRIVATE_KEY_PATH="/path/with spaces/key.pem"
mas gitops-bootstrap ...
```

!!! warning
    - Never store, copy or generate the private key inside a Git repository, and never commit it. Add `*.pem` to your global gitignore (`git config --global core.excludesfile`) as an extra safety net.
    - The CLI never prints the key. Do not echo it, `cat` it into a command line, or paste it into tickets or chat.
    - If a key has been exposed, revoke it in the GitHub App settings, generate a new one, and update every ArgoCD repository Secret that uses it.


Tekton pipeline
-------------------------------------------------------------------------------
The `gitops-bootstrap` Tekton Task and the `gitops-provision-bootstrap-cluster` and `gitops-provision-bootstrap-cluster-after-deprovision` Pipelines support the same two authentication methods as the CLI and run `mas gitops-bootstrap` internally, so the validation, private key loading and ArgoCD repository Secret are identical.

| Pipeline parameter                  | Default                  | Description                                                                                          |
|-------------------------------------|--------------------------|------------------------------------------------------------------------------------------------------|
| `github_url`, `github_revision`     | (required)               | Repository URL and branch or tag                                                                     |
| `github_pat`                        | `""`                     | Personal Access Token. When non-empty it **takes precedence** over the GitHub App                    |
| `github_app_id`                     | `""`                     | GitHub App ID                                                                                        |
| `github_app_installation_id`        | `""`                     | GitHub App Installation ID                                                                           |
| `github_enterprise_api_url`         | `""`                     | GitHub Enterprise API base URL, e.g. `https://github.ibm.com/api/v3`                                 |
| `github_proxy`                      | `""`                     | Proxy URL used by ArgoCD for the repository                                                          |
| `github_ca_cert`                    | `""`                     | CA certificate PEM content (a public certificate) to trust for the repository host                   |
| `github_skip_server_verification`   | `"false"`                | `"true"` or `"false"`                                                                                |
| `github_app_private_key_secret`     | `github-app-private-key` | Name of the Kubernetes Secret holding the private key                                                |

Existing PAT-only PipelineRuns need no changes and do not need the Secret. GitHub App authentication is selected when `github_pat` is empty. In that case `github_app_id`, `github_app_installation_id` and the private key Secret are all required, and the task fails early, naming the missing Secret, when the key is not available.

### Private key Secret
The private key is **never a pipeline parameter**, an environment variable, a command-line argument or part of any YAML. The Task mounts the Kubernetes Secret as a read-only file (`defaultMode: 0400`, `optional: true`) at `/etc/github-app/private-key.pem` and sets `GITHUB_APP_PRIVATE_KEY_PATH` to that path, so the CLI loads the key from the file exactly as it does locally. The Secret must exist in the namespace in which the PipelineRun runs and must contain the key `private-key.pem`.

Create it directly from the key file so that the contents never appear on a command line, in shell history or in a manifest (note the quotes: the default directory name contains a space):

```bash
oc create secret generic github-app-private-key \
  --from-file=private-key.pem="$HOME/Documents/Private key/github-app-private-key.pem" \
  -n <pipeline namespace>
```

Use `oc create` (not `oc apply`) so that an existing Secret is never overwritten. To rotate the key, delete the Secret and create it again. To use a different Secret name, create the Secret under that name and set `github_app_private_key_secret`.

!!! warning
    - Do not generate a Secret manifest from the key with `-o yaml` and commit it, and never place the key in a PipelineRun, ConfigMap or the pipeline definitions.
    - Restrict who can read Secrets and `get`/`exec` into pods in the namespace; anyone who can do so can read the key.

### Example PipelineRun parameters

```yaml
params:
  - name: github_url
    value: https://github.ibm.com/<org>/<repo>
  - name: github_revision
    value: <branch>
  - name: github_app_id
    value: "<app id>"
  - name: github_app_installation_id
    value: "<installation id>"
  - name: github_enterprise_api_url
    value: https://github.ibm.com/api/v3
  # github_pat is left unset (empty), so GitHub App authentication is used
```

!!! note
    - `mas gitops-bootstrap` keeps exactly one ArgoCD repository Secret per repository URL in the ArgoCD cluster namespace, for both authentication methods:
        - An existing repository Secret (label `argocd.argoproj.io/secret-type=repository`, type `git` or no type) for the same URL is reused under its existing name, even when that name is not `ghe-pat-secret`. URLs are compared ignoring scheme/host case, embedded credentials, a trailing `/` and a `.git` suffix. The repository path is also compared case-insensitively on GitHub hosts (`github.com`, `*.github.com`, `github.*` such as `github.ibm.com`, and the host of `github_enterprise_api_url`), and case-sensitively on other hosts.
        - A new Secret is created only when none matches. It is named `ghe-pat-secret`, or `ghe-repo-<8 hex characters of the sha256 of the normalized URL>` when `ghe-pat-secret` already exists for a different repository. Another repository's connection is never overwritten.
        - A reused Secret is replaced in one step: the keys managed by this command (`type`, `project`, `url`, `username`, `password`, `githubApp*`, `proxy`, `insecure`) are rewritten, so switching between a PAT and GitHub App authentication leaves no stale credentials. Other data, labels, annotations and metadata are preserved. Re-running the task is idempotent.
        - If more than one Secret matches the repository URL, the task fails and lists only their names and the namespace. Nothing is changed and nothing is ever deleted; remove or consolidate the duplicates manually and run the task again.
        - The `jq` command is required.
    - Only the key location is exposed to the step. The Task logs which authentication method is used, never the credentials.
