# Tekton Definitions

This directory holds the Tekton tasks and pipelines used to install and manage IBM Maximo Application Suite. Templates under `src/` are rendered by Ansible playbooks into `target/`, then concatenated into three bundles that are shipped in different ways.

```
tekton/
├── src/
│   ├── tasks/                    # Task templates (one .yml.j2 per Task)
│   ├── pipelines/                # Pipeline templates (one .yml.j2 per Pipeline)
│   │   ├── gitops/               # GitOps pipelines (generate -after-provision/-after-deprovision variants)
│   │   └── taskdefs/             # Pipeline fragments, inlined into pipelines at render time
│   └── ...
├── schemas/                      # JSON schemas for task/pipeline validation
├── target/                       # Generated output (gitignored, created by the build)
├── test_bundles.py               # Bundle partition invariants (see Testing)
└── test_schema.py                # Per-file schema validation of generated output
```

## The three bundles

`build/bin/build-tekton.sh` concatenates the generated files into three bundles, routing each file by its basename with a `case` statement (gitops first, then FVT, then everything else):

| Bundle | Contents | Shipped where |
|---|---|---|
| `ibm-mas-tekton.yaml` | Main: suite install/update/upgrade/backup/restore, dependencies, OCP, framework, AI Service | Copied into `image/cli/mascli/templates/` and `python/src/mas/cli/templates/` (shipped in the CLI image and PyPI package), plus GitHub artifact and Artifactory |
| `ibm-mas-tekton-fvt.yaml` | FVT/IVT (`*fvt-*`, `*ivt-*`, `aiservice-fvt*`, `aiservice-launchfvt*`) | GitHub artifact and Artifactory only — **not** shipped in the CLI |
| `ibm-mas-tekton-gitops.yaml` | All `gitops-*` tasks and pipelines | GitHub artifact and Artifactory only — **not** shipped in the CLI |

CI ([`.github/workflows/build-cli.yml`](../.github/workflows/build-cli.yml)) runs the build, uploads all three bundles as workflow artifacts, and releases all three to Artifactory. The `build-python` and `image-*` jobs download only the main bundle into their template directories.

### Routing rules and special cases

- The `gitops-*` prefix is checked **before** the FVT patterns, so it takes priority. This is why `gitops-mas-fvt-preparer` (task and pipeline) is in the **gitops** bundle, not the FVT bundle — resources that are both gitops- and fvt-flavoured belong with gitops.
- `deprovision-aiservice-deps` (and its generated `-after-deprovision` variant) is the one pipeline under `src/pipelines/gitops/` whose filename lacks the `gitops-` prefix. It is routed to the gitops bundle with an explicit case match, because it references `gitops-deprovision-*` tasks — renaming the file would change the Pipeline resource name on clusters and break automation that launches it by name.
- The generated `-after-provision` / `-after-deprovision` pipeline variants follow their parent via the same prefix rules.

### Layering rules

The gitops and FVT bundles are **additive over the main bundle**: their pipelines reference `mas-devops-*` framework tasks that live in the main bundle (e.g. `mas-devops-wait-for-tekton`). Consumers must apply `ibm-mas-tekton.yaml` first, then the gitops and/or FVT bundle. The gitops and FVT bundles are independent of each other.

### CLI runtime behaviour

The CLI ships only the main bundle: `python/src/mas/cli/cli.py` points `tektonDefsPath` at the bundled `templates/ibm-mas-tekton.yaml`, and every CLI flow that touches Tekton (install, update, upgrade, uninstall, backup, restore, AI Service install/upgrade) applies it via `updateTektonDefinitions(...)`. No CLI code launches a `gitops-*` pipeline — the gitops bundle's consumers are external automation that applies it from Artifactory.

## Generation

`build/bin/build-tekton.sh` (or `make tekton` locally) runs two Ansible playbooks:

- `generate-tekton-tasks.yml` renders `src/tasks/**/*.yml.j2` → `target/tasks/*.yaml`
- `generate-tekton-pipelines.yml` renders `src/pipelines/*.j2` → `target/pipelines/*.yaml`

Pipeline taskdefs under `src/pipelines/taskdefs/` are **inlined** into the generated pipeline YAML at Jinja render time (`lookup('template', ...)`), so there is no runtime file dependency on them. The bundling step rewrites `quay.io/ibmmas/cli:latest` image references to the version being built, and inserts a document separator before each file that lacks one — without this, a definition missing a leading `---` would silently merge into the previous one in the bundle.

## Local development

```bash
# Regenerate target/ from src/ templates and run the tekton tests
make tekton

# Or invoke the build directly
DEV_MODE=true build/bin/build-tekton.sh
```

In dev mode the image reference defaults to `quay.io/ibmmas/cli:100.0.0-pre.localbuild` (override with `VERSION`), or to an OpenShift internal registry image with `USE_OCP_REGISTRY=true`.

## Testing

- `tekton/test_schema.py` — schema-validates every generated file in `target/tasks` and `target/pipelines` against the schemas in `schemas/`.
- `tekton/test_bundles.py` — validates the bundle partition: every generated resource lands in exactly one bundle, no `gitops-*` resource remains in the main or FVT bundles, the gitops bundle contains exactly the gitops resources (including the fvt-preparers), and every `taskRef` in a bundle resolves to a Task in that bundle or the main bundle. If you add a task or pipeline and these tests fail, the file is most likely mis-routed by the `case` statement in `build-tekton.sh`.

Both run as part of `make tekton` (`pytest tekton/test_schema.py tekton/test_bundles.py`) and in CI.
