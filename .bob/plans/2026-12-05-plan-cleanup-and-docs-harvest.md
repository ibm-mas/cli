# Plan cleanup & docs harvest tracker

(Save this plan to `.bob/plans/2026-12-05-plan-cleanup-and-docs-harvest.md` as the first implementation step, per repo convention.)

## Context

An audit of all 39 plan documents in `.bob/plans/` (2026-12-04/05) classified each as **keep** (not implemented or partial), **harvest** (implemented but the mkdocs docs in `docs/` are missing/thin — the plan contains port-ready material), or **delete** (implemented, docs adequate or purely internal).

## Completed in this pass

- [x] Deleted 15 completed plans (implemented, docs adequate or internal-only — full list in git history of this commit)
- [x] Fixed the regression flagged by the audit: `python/src/mas/cli/db2_migration/app.py:14` imported `from openshift.dynamic.exceptions import NotFoundError` even though the `openshift` dependency was removed in #2402 (db2_migration was added afterwards and reintroduced the dead import). Now imports `kubernetes.dynamic.exceptions.NotFoundError`, matching the rest of the codebase.
- [x] Removed the now-dangling reference to the deleted tui-pilot-test-plan from `python/AGENTS.md`
- [x] Completed the `2026-05-20-docs-reorganization.md` leftovers (2026-12-05): deleted the dead pages (`guides/backup-restore.md`, `commands/backup.md`, `commands/restore.md` — all superseded by the split backup/restore guides), migrated the 5 live command pages (`pre-install`, `configure-mcpi`, `configtool-oidc`, `debug`, `mirror-redhat-images`) from `docs/commands/` to `docs/guides/`, added `Pre-Install RBAC` to the nav (it had never had a nav entry), added redirect_maps for all 8 old URLs, and updated the links in `index.md`, `guides/install.md`, and `guides/mirroring-v2.md`. `docs/commands/` is now empty and removed. Verified with a production `mkdocs build --strict` (passes; only pre-existing INFO about a broken in-page anchor in `mirroring-v2.md`). Plan file deleted.

## Plans kept as-is (not implemented or partial — do not harvest, do not delete)

| Plan | Why it stays |
|---|---|
| `2026-11-21-action-preview-install-update-upgrade.md` | Not started — plan only. No `--dry-run`, no action-preview annotations exist. |
| `2026-11-15-mas-console-plugin-poc.md` | Not implemented — no plugin code in this repo or sibling repos. |
| `2026-11-15-tui-visual-polish-plan.md` | Partial — phases 1–3.4 merged; phase 4 (quit confirmation, notify toasts, "Running: \<step\>" overlay title, DataTable review screen) and phase 5 (SVG screenshot export) never landed. |

## Harvest backlog

Each entry below is an implemented plan whose user-facing behavior is missing or thin in `docs/`. Port the listed material into the target doc, tick the box, then **delete the plan file**. When all boxes are ticked, delete this tracker too.

### 1. Must-gather guide refresh — `docs/guides/must-gather.md`

**Completed 2026-12-05** — all 8 plans harvested into the guide (new Collectors table, rewritten Content/output tree with `.md` indexes, Resource indexes / Reconcile logs / Summary documents sections, new Web viewer and Re-generating summaries sections) and the plan files deleted. Verified with a strict `mkdocs build` (the only strict failure is the pre-existing `catalogs/index.md` redirect leftover from `2026-05-20-docs-reorganization.md`, still in the keep list).

- [x] `2026-06-05-markdown-index-refactor.md` — the CRD `additionalPrinterColumns`-driven `.md` index format (kubectl-compatible columns, fallback columns for built-in kinds; plan's "Field Mapping System" §13-42 and Phase 6 fallback tables §236-273). Update the guide's output tree from `.txt` to `.md`.
- [x] `2026-06-05-web-viewer.md` — new "Viewing must-gather output" section: `serve` subcommand (`--dir`, `--port`, `--no-browser`), `generate --skip-manifest` fast regeneration, deep-linking/bookmarkable URLs, `index.html` + `manifest.json` file structure (plan's Usage Examples §393-402, deep linking §648-671, `--skip-manifest` §675-699).
- [x] `2026-06-07-split-manifest-per-namespace.md` — manifest v2.0 format (small root manifest + per-namespace `resources/{namespace}.json`, lazy loading), folds naturally into the web-viewer section (schemas at plan §11-56).
- [x] `2026-06-06-reconcile-logs-collection.md` — which operators/label-selectors are collected per collector (MAS Core: Suite/Workspace/CoreIDP/Addons/11 config types/Truststore; per-app operator lists for Manage/IoT/Optimizer/Predict/VI/Facilities), output path convention, ANSI-stripped logs with pod-side timestamps.
- [x] `2026-06-06-must-gather-migration-fixes.md` — pods.md column/link convention (NAME link + READY/STATUS/RESTARTS/LOGS with per-container log links, plan §94-102) and the single `resources/{namespace}/` output layout.
- [x] `2026-06-04-must-gather-python-migration.md` — the bash→Python parameter mapping (plan §108-125; note several flags like `--no-ocp`/`--summary-only` were later replaced by `--collectors`) and the corrected output-directory structure.
- [x] `2025-07-14-fix-cert-manager-workload-namespace-collection.md` — cert-manager collection is entirely unmentioned: operator-namespace resources → `resources/cert-manager/<kind>s/`, all-namespace resources (CertificateRequest/Certificate/Issuer/Order/Challenge, created in workload namespaces) → `resources/_cluster/<kind>s/all-namespaces.yaml`. Add to the output tree + a short rationale.
- [x] `2026-06-18-suite-summary-conversion.md` — the `mas must-gather summarize -d <dir>` subcommand: summary sections (MAS Environment Overview, User Registry Synchronization, Pod Health, Activated Applications, Manage details) and limitations (IdP status and licensing info not derivable from must-gather files).

### 2. TUI guide — new section/page covering the guided Textual UI

`docs/` has zero mentions of the TUI. Harvest these 3 plans together into a "Guided (TUI) mode" page or per-command Interactive sections:

- [ ] `2026-11-19-tui-upgrade-resurrection.md` — dispatch semantics (bare `mas update`/`mas upgrade` → TUI, any flag → classic CLI, `--help` falls through), workflow step list.
- [ ] `2026-11-18-tui-noninteractive-command.md` — review-screen command panel (Copy Command / Save Script), post-launch command reference revealed on success, script naming `mas-<command>-<version>.sh`.
- [ ] `2026-11-26-tui-upgrade-feedback-fixes.md` — upgrade TUI step list (instance selection → target-channel → license acceptance via Confirm & Continue → manage-foundation storage-class dropdowns with detected-provider defaults, blank = auto-detect), terminal requirements (min 70×20 with too-small notice, sidebar hidden below 100 columns), keybindings (q quit, p params), container colour note (`TEXTUAL_COLOR_SYSTEM` override, Dockerfile sets truecolor).

### 3. Command save/re-use + clipboard — Interactive sections of install/update/upgrade guides

- [ ] `2026-11-17-install-command-builder.md` — the end-of-wizard non-interactive command summary: copy-to-clipboard, save-as-script, command re-printed after pipeline launch. Today `docs/guides/install.md:389` has one sentence; update/upgrade guides say nothing.
- [ ] `2026-11-26-clipboard-availability-osc52.md` — `MAS_CLIPBOARD` value table (unset/auto, `osc52`, `off`), container/SSH rationale (works through docker / `kubectl exec -it`; supported terminals; tmux needs `set-clipboard on`), `docker run -e MAS_CLIPBOARD=off` override. CLI image bakes `MAS_CLIPBOARD=osc52` via `image/cli/Dockerfile`.

### 4. Upgrade guide additions — `docs/guides/upgrade.md`

- [ ] `2026-11-27-upgrade-target-channel-override.md` — `--next-channel` explicit-target semantics (complete override, never short-circuits with "No action required"; current-or-next-hop validation; idempotent re-run of a partially-failed upgrade), the failed-upgrade recovery scenario from the plan's Context, and the TUI target-selection step.
- [ ] `2026-11-24-cluster-wide-approval-gate-full-scope.md` — small: the enablement matrix (which pipeline tasks run the approval gate on/off; only mas-update post-update-verify sets `verify_subscription_approvals=True`) and the up-front full-scope report / approve-in-any-order behavior. Core behavior is already covered in ansible-devops `docs/olm-manual-approvals.md` — link to it.

### 5. Tekton bundles reference — maintainer docs

**Completed 2026-12-05** — landed as a new `tekton/README.md` instead of a `docs/reference/` page (user decision: bundle construction and layering is maintainer/developer-facing, not CLI-user documentation). Covers the three bundles, routing rules and special cases, layering rules, CLI runtime behaviour, generation, and local development + testing. Plan file deleted.

- [x] `2026-11-15-tekton-gitops-bundle-split.md` — the three-bundle split (`ibm-mas-tekton.yaml`, `ibm-mas-tekton-fvt.yaml`, `ibm-mas-tekton-gitops.yaml`), which bundle ships where (CLI templates vs Artifactory-only), behavior changes (gitops resources no longer in main bundle; gitops-mas-fvt-preparer* moved from FVT to gitops bundle), and the layering rule (apply main bundle first, then gitops). Plan §1, §5, §6 are near-publishable.

### 6. Install guide additions — `docs/guides/install.md`

- [ ] `2026-05-10-kafka-imageprocessor-storage.md` — `mas_manage_kafkaimageprocessor_pvc_size` param semantics (empty default = Ansible role supplies default size) and `storage_class_rwx` ReadWriteMany reuse.
- [ ] `2026-05-14-kafka-civil-image-processor.md` — `--manage-kafka` usage ("system"), Manage 9.2.0+ requirement, Kafka-provider requirement, interactive Civil → Image Processor prompt flow, default 10GB PVC / automatic `storage_class_rwx`. **Caveat:** the plan's Phase 7 tests (`python/test/install/test_manage92_civil_kafka.py`) never landed — consider adding them alongside the docs work.
- [ ] `2026-06-20-entitlement-key-validation.md` — validation behavior: interactive 3-option menu (try again / continue anyway / quit) on invalid key, warn-and-continue under `--no-confirm`, network/timeout errors treated as validation failures with distinct messages.

### 7. Troubleshooting — new page or guide section

- [ ] `2026-05-11-timeout-root-cause-analysis.md` — the Tekton timeout hierarchy (PipelineRun `timeouts.pipeline` → task `timeout` → step `timeout`, and the pipeline-timeout ÷ task-count default that silently overrides step timeouts) plus the correct-configuration YAML example (plan's "Technical Details" section). Natural home: `docs/reference/tekton-timeouts.md` or a Troubleshooting guide. **Caveat:** the plan's short-term recommendation was never applied — `tekton/src/pipelines/taskdefs/fvt-aiservice/common/taskref.yml.j2:1` still has `timeout: "2h"` instead of `"0"`; consider fixing alongside.

## Related follow-ups surfaced by the audit (code, not docs)

- ~~`image/cli/mascli/must-gather/mg-quick-summary-mas`~~ — **Resolved 2026-12-05, nothing to remove.** The entire `image/cli/mascli/must-gather/` directory (all `mg-*` bash scripts, including the quick-summary script) was deleted when the Python must-gather landed in `39b01aee2b6` (#2355). The only remaining image script is `image/cli/usr/bin/gather`, the OpenShift must-gather image entrypoint — a thin wrapper that checks cluster connectivity and runs `mas must-gather`.
- ~~`2026-05-20-docs-reorganization.md` leftovers~~ — **Resolved 2026-12-05.** Dead pages deleted, 5 command pages migrated to `guides/` with redirects, `Pre-Install RBAC` added to the nav, `docs/commands/` removed. See the completed item above; production `mkdocs build --strict` passes.
