GitOps Bootstrap
===============================================================================

Usage
-------------------------------------------------------------------------------
Usage information can be obtained using `mas gitops-bootstrap --help`.

`mas gitops-bootstrap` installs the OpenShift GitOps operator, configures ArgoCD, and registers the Git repository that holds your ArgoCD applications. ArgoCD can authenticate to that repository with either a **Personal Access Token (PAT)** or a **GitHub App**.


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

The key file should have permissions `600` and the directory that contains it `700`. The CLI prints a warning (without the key) when the permissions are wider than that, and stops with an error when the file is missing, is not a regular file, is not readable, is inside a Git repository, or does not contain an unencrypted PEM private key (`BEGIN PRIVATE KEY`, `BEGIN RSA PRIVATE KEY` or `BEGIN EC PRIVATE KEY`).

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
    - The Tekton gitops-bootstrap task only passes a PAT at present, so GitHub App authentication with a key file is available from the CLI only.
