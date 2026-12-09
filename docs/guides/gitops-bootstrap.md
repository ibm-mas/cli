GitOps Bootstrap
===============================================================================

Usage
-------------------------------------------------------------------------------
Usage information can be obtained using `mas gitops-bootstrap --help`.

`mas gitops-bootstrap` installs the OpenShift GitOps operator, configures ArgoCD, and registers the Git repository that holds your ArgoCD applications. ArgoCD can authenticate to that repository with a **GitHub App** (preferred) or a **Personal Access Token (PAT)**. Both the CLI and the [Tekton pipeline](#tekton-pipeline) support both methods.


Repository authentication
-------------------------------------------------------------------------------
| Method     | Selected when                                                                          | Required options                                                      |
|------------|----------------------------------------------------------------------------------------|-----------------------------------------------------------------------|
| GitHub App | `--github-app-id` or `--github-app-installation-id` is provided (all three credentials are then required) | `--github-app-id`, `--github-app-installation-id`, `--github-app-private-key` |
| PAT        | neither `--github-app-id` nor `--github-app-installation-id` is provided               | `--github-pat`                                                        |

**GitHub App authentication takes priority.** Providing the App ID or the Installation ID selects GitHub App authentication, which requires the App ID, the Installation ID and the private key. If any of the three is missing the command fails and names the missing credential, even when a PAT is also supplied; it never falls back to the PAT. If a PAT and complete GitHub App credentials are supplied, the GitHub App is used and the PAT is ignored. The PAT is used only when neither the App ID nor the Installation ID is provided. A private key on its own (for example one injected from a shared Secret) does not select GitHub App authentication. When no PAT and no complete GitHub App credentials are supplied the command fails.

The repository Secret is always created with `type: git` and `project: mas`.

| Option / environment variable                                          | Description                                                                                         |
|------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------|
| `--github-url` / `APP_REPO_URL`                                        | Repository URL                                                                                      |
| `--github-revision` / `APP_REPO_REVISION`                              | Branch or tag                                                                                       |
| `--github-pat` / `APP_REPO_PAT`                                        | Personal Access Token. Only used when neither the GitHub App ID nor the Installation ID is provided               |
| `--github-app-id` / `GITHUB_APP_ID`                                    | GitHub App ID                                                                                       |
| `--github-app-installation-id` / `GITHUB_APP_INSTALLATION_ID`          | GitHub App Installation ID                                                                          |
| `--github-app-private-key` / `GITHUB_APP_PRIVATE_KEY`                  | Private key PEM **content** (not a file path)                                                       |
| `--github-enterprise-api-url` / `GITHUB_ENTERPRISE_API_URL`            | GitHub Enterprise API base URL, e.g. `https://github.ibm.com/api/v3`. Optional                      |
| `--github-proxy` / `GITHUB_PROXY`                                      | Proxy URL used by ArgoCD to reach the repository (written to the repository Secret only). Optional  |
| `--github-skip-server-verification` / `GITHUB_SKIP_SERVER_VERIFICATION`| `true` or `false` (default `false`). When `true` the repository Secret is created with `insecure: "true"`. Optional |
| `--github-ca-cert` / `GITHUB_CA_CERT`                                  | CA certificate PEM content for the GitHub host. Optional, separate from the private key             |


GitHub App private key
-------------------------------------------------------------------------------
The private key is supplied as **PEM content** in the `GITHUB_APP_PRIVATE_KEY` environment variable or the `--github-app-private-key` option. A file path is not accepted and there is no private key file or `GITHUB_APP_PRIVATE_KEY_PATH` variable. The content must be an unencrypted PEM private key (PKCS#8, RSA or EC); Windows line endings are normalised. The content is placed in the `githubAppPrivateKey` field of the ArgoCD repository Secret and is never printed.

Prefer the environment variable over the option, because command-line arguments are visible in shell history and the process list:

```bash
export GITHUB_APP_PRIVATE_KEY="$(cat /secure/location/github-app-key.pem)" # pragma: allowlist secret

mas gitops-bootstrap \
  --account-id <account> \
  --sm-aws-secret-region <region> --sm-aws-secret-key <key> --sm-aws-access-key <key> \
  --github-url https://github.ibm.com/<org>/<repo> \
  --github-revision <branch> \
  --github-app-id <app id> \
  --github-app-installation-id <installation id> \
  --github-enterprise-api-url https://github.ibm.com/api/v3
```

!!! warning
    - Never store, copy or generate the private key inside a Git repository, and never commit it.
    - The CLI never prints the key. Do not echo it or paste it into tickets or chat.
    - If a key has been exposed, revoke it in the GitHub App settings, generate a new one, and update every ArgoCD repository Secret that uses it.


Tekton pipeline
-------------------------------------------------------------------------------
The `gitops-bootstrap` Tekton Task and the `gitops-provision-bootstrap-cluster` and `gitops-provision-bootstrap-cluster-after-deprovision` Pipelines support the same authentication methods as the CLI and run `mas gitops-bootstrap` internally, so the authentication selection, private key validation and ArgoCD repository Secret are identical.

| Pipeline parameter                  | Default                  | Description                                                                                          |
|-------------------------------------|--------------------------|------------------------------------------------------------------------------------------------------|
| `github_url`, `github_revision`     | (required)               | Repository URL and branch or tag                                                                     |
| `github_pat`                        | `""`                     | Personal Access Token. Only used when neither the GitHub App ID nor the Installation ID is provided                |
| `github_app_id`                     | `""`                     | GitHub App ID                                                                                        |
| `github_app_installation_id`        | `""`                     | GitHub App Installation ID                                                                           |
| `github_enterprise_api_url`         | `""`                     | GitHub Enterprise API base URL, e.g. `https://github.ibm.com/api/v3`                                 |
| `github_proxy`                      | `""`                     | Proxy URL used by ArgoCD for the repository                                                          |
| `github_ca_cert`                    | `""`                     | CA certificate PEM content (a public certificate) to trust for the repository host                   |
| `github_skip_server_verification`   | `"false"`                | `"true"` or `"false"`                                                                                |

### Credential sources

| Credential                    | Source                                                  |
|-------------------------------|---------------------------------------------------------|
| `GITHUB_PAT`                  | `github_pat` pipeline parameter                         |
| `GITHUB_APP_ID`               | `github_app_id` pipeline parameter                      |
| `GITHUB_APP_INSTALLATION_ID`  | `github_app_installation_id` pipeline parameter         |
| `GITHUB_APP_PRIVATE_KEY`      | `secure-properties` Secret in the PipelineRun namespace |

The Task sets `GITHUB_PAT`, `GITHUB_APP_ID` and `GITHUB_APP_INSTALLATION_ID` explicitly from the pipeline parameters, and explicit environment variables take precedence over `envFrom`. Any PAT, App ID or Installation ID values stored in `secure-properties` are therefore not used by this Task. Only `GITHUB_APP_PRIVATE_KEY` is read from the Secret, and it must contain valid PEM content with actual newline characters.

### Private key
The private key is **never a pipeline parameter** or a command-line argument. The Task reads the `GITHUB_APP_PRIVATE_KEY` environment variable (PEM content) from the `secure-properties` Secret in the namespace in which the PipelineRun runs (`envFrom`). The Secret is referenced as `optional: true`, so PAT-only runs work in namespaces that have no `secure-properties` Secret. No separate private key Secret, volume or `github_app_private_key_secret` parameter exists any more.

- **Provisioning:** this repository only consumes `secure-properties`; it does not create it or define its keys. The Secret, including the `GITHUB_APP_PRIVATE_KEY` key, must be provisioned in the PipelineRun namespace by the owner of that deployment (outside this repository). GitHub App authentication through the Tekton pipeline is only usable once that key exists in the target namespace.
- **Format:** the value must be the PEM text with **real newlines**. A value that holds the characters `\n` instead of line breaks is rejected with `GITHUB_APP_PRIVATE_KEY must contain the PEM content of the private key`. The CLI does not unescape `\n`, so the Secret owner must store the key unescaped.
- **Missing key:** because the Secret is optional, a missing Secret or key is not reported by Tekton. Providing the App ID or Installation ID without the key makes the Task fail with `GitHub App credentials are incomplete ... Missing: --github-app-private-key (GITHUB_APP_PRIVATE_KEY)`.
- **Shared Secret:** a `GITHUB_APP_PRIVATE_KEY` that is present without the App ID or Installation ID is ignored and the PAT is used. <!-- pragma: allowlist secret -->

!!! warning "Compatibility"
    The `github_app_private_key_secret` parameter (and the `github-app-private-key` Secret mounted at `/etc/github-app`) existed only on unreleased branches of this repository and is not on `master`. A PipelineRun maintained outside this repository that still sets `github_app_private_key_secret` will be rejected by Tekton because the parameter is no longer declared. Remove the parameter from such PipelineRuns and move the key into `secure-properties` as `GITHUB_APP_PRIVATE_KEY`.

!!! warning
    - Never place the key in a PipelineRun, ConfigMap or the pipeline definitions.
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
  # GITHUB_APP_PRIVATE_KEY is provided by the secure-properties Secret.
  # GitHub App authentication takes priority even when github_pat is also set; incomplete App credentials fail
```

!!! note
    - `mas gitops-bootstrap` keeps exactly one ArgoCD repository Secret per repository URL in the ArgoCD cluster namespace, for both authentication methods:
        - An existing repository Secret (label `argocd.argoproj.io/secret-type=repository`, type `git` or no type) for the same URL is reused under its existing name, even when that name is not `ghe-pat-secret`. URLs are compared ignoring scheme/host case, embedded credentials, a trailing `/` and a `.git` suffix. The repository path is also compared case-insensitively on GitHub hosts (`github.com`, `*.github.com`, `github.*` such as `github.ibm.com`, and the host of `github_enterprise_api_url`), and case-sensitively on other hosts.
        - A new Secret is created only when none matches. It is named `ghe-pat-secret`, or `ghe-repo-<8 hex characters of the sha256 of the normalized URL>` when `ghe-pat-secret` already exists for a different repository. Another repository's connection is never overwritten.
        - A reused Secret is replaced in one step: the keys managed by this command (`type`, `project`, `url`, `username`, `password`, `githubApp*`, `proxy`, `insecure`) are rewritten, so switching between a PAT and GitHub App authentication leaves no stale credentials. Other data, labels, annotations and metadata are preserved. Re-running the task is idempotent.
        - If more than one Secret matches the repository URL, the task fails and lists only their names and the namespace. Nothing is changed and nothing is ever deleted; remove or consolidate the duplicates manually and run the task again.
        - The `jq` command is required.
    - The proxy is only passed to ArgoCD through the repository Secret; the CLI does not route its own `oc` or `argocd` connections through it. TLS verification stays enabled unless `github_skip_server_verification` is `"true"`.
