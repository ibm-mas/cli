# AWS Provisioning Guide Audit

## Objective
Audit [`docs/guides/provision-aws.md`](../../docs/guides/provision-aws.md) for accuracy against the actual `mas provision-aws` implementation, validate every link, and ensure consistency with the sister provisioning guides. Fix inaccuracies found in the guide (and report, but do not silently change, any issues found in the CLI script).

## Design Decisions / Audit Criteria

### Sources of truth
| Concern | Source of truth |
|---|---|
| Flags, env vars, required vs optional, defaults | [`image/cli/mascli/functions/provision_aws`](../../image/cli/mascli/functions/provision_aws) (`provision_aws_help`, `provision_aws_noninteractive`, `set_default_vars`, `set_sno_vars`) |
| Interactive prompts and their order | `provision_aws_interactive` in the same file |
| Command dispatch (`aws` / `provision-aws` aliases) | [`image/cli/mascli/mas`](../../image/cli/mascli/mas) lines ~42, ~163-172 |
| Underlying playbook behaviour (storage, IAM, DNS, outputs) | `ibm.mas_devops.ocp_aws_provision` (external Ansible collection; check Ansible docs via `ibm-mas/ansible-devops` docs if reachable, otherwise mark claim as "unverifiable" rather than guessing) |
| Doc structure/style | Sister guides: [`provision-rosa.md`](../../docs/guides/provision-rosa.md), [`provision-roks.md`](../../docs/guides/provision-roks.md), [`provision-fyre.md`](../../docs/guides/provision-fyre.md) |
| Navigation/redirects | [`mkdocs.yml`](../../mkdocs.yml) (nav line 13, redirect line 107), [`docs/index.md`](../../docs/index.md) line 78 |

### Candidate issues already spotted during planning (to be confirmed, not yet fixed)
1. **Pull secret URL mismatch** - guide uses `console.redhat.com/openshift/install/pull-secret`; CLI interactive prompt points at `access.redhat.com/management`. Decide which is correct/current and align.
2. **"outputs the OpenShift web console URL and cluster credentials"** (guide, Accessing Your Cluster) - script only prints `Connected to OCP cluster: https://<console route>`; no credentials are printed. Likely inaccurate.
3. **Interactive step order** - guide lists: AWS creds, pull secret, cluster name/region/domain, SNO, version, confirm. Script order matches roughly but cluster name/region/domain/SNO prompts and the version menu (options 1-7, default `1` = 4.22) should be verified exactly. Guide does not mention the version menu or its MAS compatibility mapping.
4. **OCP version examples** - guide uses `latest-4.22`/`latest-4.16`; help text in script says `4.16_openshift` (ROKS-style, likely stale in script). Verify accepted format and flag script help as a separate finding.
5. **`-f` required but not validated non-interactively** - help marks `-f/IPI_PULL_SECRET_FILE` as required, but `provision_aws_noninteractive` does not check it is set or that the file exists. Guide should stay accurate to documented behaviour; note script gap in report.
6. **`-s` argument** - `-s` consumes a value (`true`/`false`); guide's usage (`-s true`) is consistent; confirm the "default: false" claim (script has no explicit default; unset == non-SNO).
7. **Unverified claims** - IAM permission list (EC2, VPC, S3, IAM, Route 53), `gp3-csi`/`gp2` storage classes, ODF/EFS post-provisioning, "3 workers minimum requirement", and the SNO "250 GB root volume" (script confirms 250 via `IPI_ROOTVOLUME_SIZE`; IBM docs link is in script comment).
8. **Docker examples** - volume mounts `~/.pull-secret.json` -> `/tmp/pull-secret.json`; confirm `IPI_PULL_SECRET_FILE` path matches the in-container path; no AWS creds passed via `-e`, relies on flags (consistent with ROSA guide). Compare against ROSA/ROKS/FYRE docker patterns for any missing `-v` mounts for persisted state.
9. **Sister-guide consistency** - AWS guide lacks sections present in others (e.g. troubleshooting in FYRE); decide whether to add or just note. ROSA guide cross-links to AWS guide; AWS guide cross-links to ROSA (verify link target and wording are symmetric).
10. **Dead/odd content** - `IPI_DIR` default `${HOME}/masconfig/sno` even for non-SNO (script oddity; report only).

### Link validation rules
- Internal links: resolve relative to `docs/guides/`; target file must exist and, if anchor is used, heading must exist.
- External links: HTTP status 200 (follow redirects); record final URL; flag redirects to generic landing pages.
- MAS system requirements link (`https://www.ibm.com/docs/en/mas-cd/continuous-delivery`) must match what sister guides use.

### Consistency checklist (vs ROSA/ROKS/FYRE)
- Title and section order: Overview, Preparation, Cluster Configuration, Provisioning Modes, Command Reference, Post-Provisioning Steps (+ Next Steps).
- Underline style (`===` / `---`), `!!! note` / `!!! warning` admonitions, heading levels.
- Command Reference format (`-x, --long ENV_VAR - description (required)`), grouping, and ordering matches the script help text.
- `#pragma: allowlist secret` on secret-bearing example lines.
- "Next Steps" link style and targets.
- Present in `mkdocs.yml` nav, redirect map, `docs/index.md` command table, and linked from `install.md` and `aiservice-install.md`.

## Critical Rules
- **Do not modify the CLI script or any non-doc file**; record script issues in the audit findings section of this plan only.
- Only edit `docs/guides/provision-aws.md` (and other docs only if a broken cross-reference requires it); every change must trace to a confirmed finding.
- Never assert a claim as correct without evidence from the script, repo, or a fetched/cited authoritative page; mark unverifiable claims as such and remove or soften wording rather than guess.
- Preserve the existing uncommitted changes in `docs/guides/provision-aws.md` (git shows it as modified); review with `git diff` before editing.
- Do not introduce real credentials; keep `#pragma: allowlist secret` markers.
- **Track progress ONLY in this plan document (mark `[x]`), NOT in chat todo lists. Do not use `update_todo_list`.**

## Execution Plan

### Phase 1 - Baseline and implementation cross-check
Objective: establish what the CLI actually does. Use **new_task** to run this phase.
- [x] **1.1** Run `git diff docs/guides/provision-aws.md` to understand pending local edits
- [x] **1.2** Build a flag/env-var matrix from `provision_aws_help` and `provision_aws_noninteractive`; compare with the guide's Command Reference (names, short/long flags, required/optional, defaults)
- [x] **1.3** Compare Non-Interactive examples (env vars and docker commands) against accepted flags and required-variable checks
- [x] **1.4** Compare "interactive session will" list with `provision_aws_interactive` prompt order and the OCP version menu (1-7)
- [x] **1.5** Compare SNO section (1 control plane, 0 compute, 250 GB root volume) with `set_sno_vars`
- [x] **1.6** Compare Post-Provisioning claims with the final `echo` / `oc` lines in `provision_aws()`
- [x] **1.7** Record findings in the "Audit Findings" section below
- [x] **1.8** Validation: every finding cites file and line

### Phase 2 - Link validation
Objective: verify all links in the guide. Use **new_task** to run this phase.
- [x] **2.1** Extract all links from `provision-aws.md` (`provision-rosa.md`, `install.md`, `console.redhat.com/...pull-secret`, `ibm.com/docs/en/mas-cd/continuous-delivery`)
- [x] **2.2** Verify internal link targets exist under `docs/guides/`
- [x] **2.3** Fetch each external link (web fetch tool) and record status / final URL
- [x] **2.4** Compare the pull secret URL with the one in the CLI prompt and in sister guides; decide canonical URL
- [x] **2.5** Verify inbound links to this guide: `mkdocs.yml` (nav + redirect), `docs/index.md`, `install.md`, `aiservice-install.md`, `provision-rosa.md`
- [x] **2.6** Record findings; Validation: no unchecked link remains

### Phase 3 - External/unverifiable claims
Objective: substantiate or soften claims not backed by the script. Use **new_task** to run this phase.
- [x] **3.1** Check Red Hat docs for OpenShift IPI on AWS required IAM permissions; compare with guide wording (EC2, VPC, S3, IAM, Route 53)
- [x] **3.2** Check Red Hat docs for default AWS storage classes (`gp3-csi`, `gp2`) for the target OCP versions
- [x] **3.3** Check Red Hat/IBM docs for ODF / EFS statements and the "3 workers minimum" claim; check IBM MAS docs for SNO 250 GB prerequisite (URL referenced in script comment)
- [x] **3.4** Check the OCP-to-MAS compatibility shown in the CLI menu against the MAS system requirements; avoid hardcoding anything not supported
- [x] **3.5** Record each claim as Verified / Corrected / Removed with source

### Phase 4 - Sister-guide consistency review
Objective: align structure and style. Use **new_task** to run this phase.
- [x] **4.1** Diff section structure of AWS guide vs ROSA, ROKS, FYRE
- [x] **4.2** Check admonition, heading, code-block and secret-marker conventions
- [x] **4.3** Check docker example conventions (pull-secret mounts, `--pull always`, `--no-confirm`)
- [x] **4.4** Check the ROSA <-> AWS cross-reference is symmetric and the distinction (IPI self-managed vs managed ROSA) is stated consistently
- [x] **4.5** Decide per gap (e.g. Troubleshooting section) whether to add or just report; record decision

### Phase 5 - Apply corrections
Objective: edit the guide based on confirmed findings only. Use **new_task** to run this phase.
- [x] **5.1** Fix inaccurate statements (e.g. credentials output claim, pull secret URL, version menu description) per Phases 1-4
- [x] **5.2** Fix broken/outdated links
- [x] **5.3** Apply consistency edits (structure, wording, admonitions)
- [x] **5.4** Soften or remove unverifiable claims
- [x] **5.5** Update this plan: mark each finding Fixed / Reported-only / No change
- [x] **5.6** Validation: re-read the full guide against the findings list

## Audit Findings
_(Populate during execution; one row per finding: ID, location, issue, evidence, resolution)_

| ID | Location in guide | Issue | Evidence | Resolution |
|---|---|---|---|---|
| F1 | Accessing Your Cluster | Claimed CLI outputs console URL **and cluster credentials** | `provision_aws` lines 216-219 only echo `Connected to OCP cluster: https://<route>` | Fixed: now says it prints the console URL |
| F2 | Storage | Claimed `gp3-csi`/`gp2` auto-configured and ODF/EFS options; unsupported by script or ansible-devops `ocp_provision` docs (EFS is only configured for ROSA) | ansible-devops ocp_provision role docs; no storage logic in `provision_aws` | Fixed: reworded to defer to `oc get storageclass`; RWX configured separately |
| F3 | Cluster Configuration (workers) | "3 workers - Minimum requirement" | ansible-devops: `ipi_compute_replicas` min 2, 3+ recommended for HA | Fixed: "Recommended for high availability" |
| F4 | AWS Account/IAM | Permission list included S3, omitted ELB | ansible-devops `aws_access_key_id`: VPC, EC2, ELB, Route53, IAM | Fixed: list aligned |
| F5 | Interactive Mode | Version step omitted menu (1-7, default 4.22) and `-v` volume path mismatch with interactive prompt | `provision_aws_interactive` lines 154-190 | Fixed: described menu; added instruction to enter `/tmp/pull-secret.json` |
| F6 | Pull secret link | Guide uses `console.redhat.com/openshift/install/pull-secret`; CLI prompt says `access.redhat.com/management` | curl: both 200 (latter redirects to SSO login). Red Hat docs reference Hybrid Cloud Console | No change: guide URL is valid and preferred; CLI text reported below |
| F7 | Links | `console.redhat.com/.../pull-secret` 200; `ibm.com/docs/en/mas-cd/continuous-delivery` 200 (redirects to `/masv-and-l/cd`, same URL used in ROSA/ROKS guides); `provision-rosa.md`, `install.md` exist; inbound links from `mkdocs.yml` (nav l.13, redirect l.107), `docs/index.md` l.78, `install.md` l.29, `aiservice-install.md` l.39, `provision-rosa.md` l.11 all valid | curl, grep | No change |
| F8 | Version examples | `latest-4.22` / `latest-4.16` format | Script menu maps to `latest-X.Y`; ansible-devops also allows `4.22`, `4.22.2` | No change; valid |
| F9 | SNO / flags / env vars / docker examples | Match script (1 control plane, 0 compute, 250 GB; all flags, env vars, required set) | `provision_aws_help`, `set_sno_vars`, `provision_aws_noninteractive` | No change |
| F10 | Command Reference `-f` "(required)" and `-s` "default: false" | `-f` is documented required, though not enforced non-interactively; `-s` unset = non-SNO | script lines 83-93 | No change (matches help text) |
| F11 | Structure vs ROSA/ROKS/FYRE | Section order, underline style, admonitions, `#pragma: allowlist secret` markers, Next Steps link consistent. ROSA cross-link to AWS symmetric. No Troubleshooting section (only FYRE has one) | grep of headings | No change; Troubleshooting not added (not required, no verified content) |
| F12 | Docker examples vs sister guides | Sister guides (ROSA/ROKS) have no volume mounts; AWS needs a pull secret mount so the extra `-v` is justified | guides grep | No change |

### Script issues reported only (not fixed)
- Help text says `-v` e.g. `4.16_openshift` (ROKS format); AWS IPI uses `latest-X.Y`/`X.Y`.
- Interactive pull secret prompt text mentions "MAS license file (license.dat)" and points to `access.redhat.com/management`, both unrelated/stale for a pull secret.
- Non-interactive mode does not validate `IPI_PULL_SECRET_FILE` is set or exists.
- `set_default_vars` sets `IPI_DIR=${HOME}/masconfig/sno` even for non-SNO clusters.
- Guide's `IPI_BASE_DOMAIN` example `buyermas4aws.com` is copied from script help; harmless.

## Final Validation
- [x] Every flag, env var, default and required/optional marker in the guide matches `provision_aws_help` and `provision_aws_noninteractive`
- [x] Every internal link resolves to an existing file/anchor; every external link returns 200 (or documented redirect) and the pull secret URL decision is recorded
- [x] No unverifiable claim remains stated as fact
- [x] Structure/style matches ROSA/ROKS guides; cross-references symmetric
- [x] Docs build cleanly: `.venv-docs/bin/python -m mkdocs build --strict`
- [x] `git diff` shows changes only in `docs/guides/provision-aws.md` (plus this plan)
- [x] No secrets introduced; `#pragma: allowlist secret` markers preserved
- [x] Plan checkboxes and Audit Findings table fully updated

Troubleshooting: if `mkdocs` is unavailable, validate manually by checking relative paths with `glob`/`grep`; if an external link is unreachable due to network/auth, record as "unverified" with the reason rather than marking it valid.
