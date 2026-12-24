Must-Gather
===============================================================================

Overview
-------------------------------------------------------------------------------
The must-gather tool collects diagnostic information from IBM Maximo Application Suite (MAS) installations on OpenShift clusters. It gathers cluster resources, application configurations, logs, and other diagnostic data into a compressed archive for troubleshooting and support purposes.

Each resource type is indexed as a markdown table (using the same columns `kubectl get` shows), operator reconcile logs are organized per controller instance, and summary documents plus a browser-based web viewer are generated automatically at the end of the collection.

Usage
-------------------------------------------------------------------------------
:::mas-cli-usage
module: mas.cli.must_gather.arg_parser
parser: mustGatherArgParser
ignore_description: true
ignore_epilog: true
:::

Collectors
-------------------------------------------------------------------------------
Collection is organized into collectors, selected with `--collectors` (comma-separated, case-insensitive; all run by default):

| Collector | Content |
|---|---|
| `ocp` | Cluster-scoped OpenShift resources: namespaces, nodes, cluster versions, operators (CSVs, subscriptions, install plans, catalog sources), CRDs, storage classes |
| `db2` | Db2u clusters and supporting resources in the Db2 namespaces |
| `kafka` | Kafka clusters (AMQ Streams / Strimzi) |
| `mongodb` | MongoDBCommunity deployments |
| `cp4d` | Cloud Pak for Data resources |
| `cert-manager` | Cert-manager operator configuration and certificates (see below) |
| `grafana` | Grafana operator and dashboards |
| `sls` | IBM Suite Licensing Service (see [SLS Collection](#sls-collection)) |
| `mas` | MAS Core and MAS application namespaces |
| `rhoai` | Red Hat OpenShift AI resources |
| `aiservice` | MAS AI Service instances and tenants |
| `lic` | IBM Licensing operators and resources |
| `pipelines` | OpenShift Pipelines (Tekton) resources |
| `amlen` | IBM Amlen messaging resources |

!!! note "Cert-manager collection"
    Cert-manager creates most of its resources in **workload namespaces** (for example `mas-inst1-core` or the SLS namespace), not in the operator namespace. The collector therefore works in two parts:

    - `CertManager` and `ClusterIssuer` are collected into the operator namespaces (`resources/cert-manager/` and `resources/cert-manager-operator/`)
    - `CertificateRequest`, `Certificate`, `Issuer`, `Order`, and `Challenge` are collected across **all namespaces** into `resources/_cluster/<kind>s/all-namespaces.yaml`, so workload certificates are not missed

Content
-------------------------------------------------------------------------------

```
/must-gather/
├── 20230423-204411                              # Timestamped output directory
│   ├── index.html                               # Web viewer (see "Web viewer")
│   ├── manifest.json                            # Web viewer root manifest
│   ├── reconcile-logs/
│   │   └── mas-inst1-core/
│   │       ├── suite/
│   │       │   └── inst1/
│   │       │       ├── 20230423-172432.log
│   │       │       └── 20230423-204010.log
│   │       ├── workspace/
│   │       │   └── inst1/
│   │       │       └── 20230423-113224.log
│   │       └── mongocfg/
│   │           └── inst1/
│   │               └── 20230423-130043.log
│   ├── licensing/
│   │   └── mas-inst1-licensing.md               # Licensing summary
│   ├── resources/
│   │   ├── _cluster/                            # Cluster-scoped resources
│   │   │   ├── clusterserviceversions.md        # One index per resource type
│   │   │   ├── clusterversions.md
│   │   │   ├── namespaces.md
│   │   │   ├── nodes.md
│   │   │   ├── subscriptions.md                 # Subscription summary
│   │   │   ├── clusterserviceversions/
│   │   │   │   └── <one YAML definition per ClusterServiceVersion>
│   │   │   ├── certificaterequests/
│   │   │   │   └── all-namespaces.yaml          # cert-manager, all namespaces
│   │   │   └── ...
│   │   ├── mas-inst1-core.json                  # Per-namespace web viewer manifest
│   │   ├── mas-inst1-core/
│   │   │   ├── _summary.md                      # MAS instance summary document
│   │   │   ├── pods.md
│   │   │   ├── secrets.md
│   │   │   ├── deployments.md
│   │   │   ├── deployments/
│   │   │   │   └── <one YAML definition per Deployment>
│   │   │   ├── pods/
│   │   │   │   └── <app label>/                 # Pods grouped by their app label
│   │   │   │       ├── inst1-coreapi-28037940-njx4.yaml
│   │   │   │       └── logs/
│   │   │   │           └── inst1-coreapi-28037940-njx4_coreapi.log
│   │   │   └── ...
│   │   ├── mas-inst1-manage/                    # One directory per MAS namespace
│   │   │   └── ...
│   │   └── <dependency namespaces: db2u, ibm-common-services, ...>
└── must-gather-20230423-204411.tgz              # Compressed archive
```

### Resource indexes

Every resource type collected from a namespace is summarized in a markdown table at `resources/<namespace>/<kind>s.md`, next to a directory holding the full YAML definition of each resource. The table columns match what `kubectl get <kind>` displays: for custom resources they are taken from the CRD's `additionalPrinterColumns` (resolved via JSONPath), and built-in kinds (Pods, Services, Secrets, etc.) have equivalent fallback columns defined. The first column of each table links to the resource's YAML file.

`pods.md` is a special index with fixed columns — `NAME`, `READY`, `STATUS`, `RESTARTS`, and `LOGS`:

- `NAME` links to the pod's YAML definition
- `LOGS` contains one link per container, pointing at that container's collected log file

Pods are grouped under `pods/<app label>/`, using the pod's `job-name` or `app` label (or a name derived from the pod name when neither is present).

Resources collected across all namespaces (such as the cert-manager certificate kinds) are written as a single `all-namespaces.yaml` file instead of per-resource files.

### Reconcile logs

Reconciliation logs are collected from the operators that manage MAS and its dependencies, and organized as `reconcile-logs/<namespace>/<kind>/<instance>/<timestamp>.log` — one file per reconciliation, with ANSI escape codes stripped and the pod-side timestamps preserved.

Operators are located by label selector (primarily `control-plane`, with `mas.ibm.com/appType` for Manage/IoT sub-components):

| Collected from | Operators |
|---|---|
| MAS Core (`mas-inst1-core`) | `ibm-mas`, `ibm-mas-ws`, `ibm-mas-coreidp`, `ibm-mas-addons`, the 11 config operators (`ibm-mas-cfg-*`: ai, app, bas, idp, mcpi, scim, jdbc, mongo, kafka, objectstorage, smtp), `ibm-truststore-mgr` |
| Manage | `ibm-mas-manage`, `entitymgr-ws-operator`, `imagestitching-entitymgr-operator`, `healthext-entitymgr-ws-operator`, `maxinstudb`, `serverBundle` |
| Monitor | `ibm-mas-monitor`, `entitymgr-ws-operator` |
| IoT | `ibm-iot-operator`, `workspace-operator`, and the IoT component operators (actions, auth, datapower, devops, dm, dsc, edgeconfig, fpl, guardian, mbgx, mfgx, monitor, orgmgmt, provision, registry, state, webui) |
| Optimizer | `ibm-mas-optimizer` and the optimizer component operators (adminui, api, execution-service) |
| Predict | `ibm-mas-predict`, `aiexpts-service`, `mat-service`, `predict-api`, `entitymgr-ws-operator` |
| Visual Inspection | `ibm-mas-visualinspection`, `gpu-operator` |
| Facilities | `ibm-mas-facilities` |
| SLS and AI Service | `controller-manager`, `ibm-truststore-mgr` |

### Summary documents

At the end of a collection (and on demand, see [Re-generating summaries](#re-generating-summaries)), the following summaries are generated from the collected files:

- `resources/_cluster/subscriptions.md` — cluster-wide subscription status (catalog source, installed CSV, and health of every subscription in the must-gather)
- `nodes.md` — node status, updated with links to the pods running on each node
- `resources/mas-<instance>-core/_summary.md` — a per-instance MAS summary: version information, SSO configuration, identity provider status, licensing information, user self-registration configuration, user registry synchronization reports, critical pod health, and (when Manage is installed) server bundle and PodTemplate configuration
- `licensing/mas-<instance>-licensing.md` — licensing summary per instance

Web viewer
-------------------------------------------------------------------------------
A self-contained web viewer is generated automatically as part of every collection. The must-gather directory contains everything needed to browse it — no cluster access is required:

- `index.html` — the viewer application (single-page, no external dependencies)
- `manifest.json` — a small root manifest (version 2.0) listing the namespaces present and the files outside `resources/`
- `resources/<namespace>.json` — one manifest per namespace, containing that namespace's file tree. Namespace manifests are loaded on demand, which keeps large must-gathers fast to open and search

The viewer provides file-tree navigation, markdown/YAML/log rendering, search across the archive, and deep-linking — the URL identifies the file being viewed, so a link to a specific resource can be bookmarked or shared.

To view a must-gather, serve its directory over HTTP:

```bash
mas-cli must-gather serve --dir /mnt/home/must-gather/20230423-204411
```

The server listens on port 8000 by default (`--port` to change it) and serves YAML and log files as plain text.

If the viewer files are missing or you want to regenerate them (for example after adding files to the directory), use the module-level generate command; `--skip-manifest` reuses the existing manifest and only refreshes `index.html`:

```bash
python -m mas.cli.must_gather.web_viewer generate --dir /mnt/home/must-gather/20230423-204411
```

Re-generating summaries
-------------------------------------------------------------------------------
Summaries can be regenerated for an existing must-gather directory without connecting to a cluster — for example after a newer CLI release adds summary content the original collection did not generate:

```bash
mas-cli must-gather summarize --dir /mnt/home/must-gather/20230423-204411
```

Running without cluster-admin
-------------------------------------------------------------------------------
By default `mas must-gather` needs an account that can read the whole cluster. If you do not have cluster-admin access, a cluster administrator can create a read-only account for a MAS instance with `mas setup-rbac`:

```bash
# As a cluster administrator
mas setup-rbac --mas-instance-id inst1 --action must-gather
```

Then log in with the token of that account and run the must-gather for the same instance:

```bash
MUST_GATHER_TOKEN=$(oc -n mas-inst1-pipelines get secret mas-inst1-must-gather-token -o jsonpath="{.data.token}" | base64 -d)
oc login --token $MUST_GATHER_TOKEN --server https://myocp.net

mas must-gather -d /mnt/home/must-gather --mas-instance-ids inst1
```

- The account can only read the MAS instance it was created for, so always set `--mas-instance-ids`. Without it, the SLS of the instance is not found and is not collected.
- The dependencies (SLS, Db2, MongoDB, Kafka, Grafana, cert-manager, Cloud Pak for Data, Red Hat OpenShift AI) and the AI Service are not included by default. Add `--include-dependencies`, `--aiservice-instance-id` and `--extra-namespaces` to `mas setup-rbac` to grant them, and use the same namespaces with `--extra-namespaces` when you run `mas must-gather`.
- A resource that the account is not allowed to read is skipped and a warning is written to `must-gather.log`. The must-gather still completes, but with less content.

See [Minimal RBAC](../examples/minimal-rbac.md#must-gather) for what each option grants.

Examples
-------------------------------------------------------------------------------

### Basic Collection
Collect data for all MAS instances, critical cluster resources, and most MAS dependencies (Db2, Cloud Pak Foundational Services, Cloud Pak for Data, etc).

```bash
uvx mas-cli must-gather -d /mnt/home/must-gather
```

### Quick Collection
This must-gather will omit pod logs, it runs faster but collects less diagnostic data.

```bash
uvx mas-cli must-gather -d /mnt/home/must-gather --no-logs
```

### Target Specific MAS Instance
By setting `--mas-instance-ids` to a comma-separated list of instance IDs you can instruct the must-gather to focus on specific instances only.

```bash
uvx mas-cli must-gather -d /mnt/home/must-gather --mas-instance-ids inst1
```

### Target Specific Applications
Setting `--mas-app-ids` to a comma-separated list of MAS application IDs will restrict the MAS-specific must-gather to those applications only, which can be combined with `--collectors` & `--mas-instance-ids` to focus the collection to a specific namespace/MAS application.

```bash
# Target Core in inst1, skip OCP and dependencies
uvx mas-cli must-gather -d /mnt/home/must-gather --collectors mas --mas-instance-ids "inst1" --mas-app-ids "core"

# Target Core + Manage in inst2, skip OCP and dependencies
uvx mas-cli must-gather -d /mnt/home/must-gather --collectors mas --mas-instance-ids "inst2" --mas-app-ids "core,manage"

# Collect only MAS and SLS, skip OCP and other dependencies
uvx mas-cli must-gather -d /mnt/home/must-gather --collectors mas,sls --mas-instance-ids "inst3" --mas-app-ids "manage"
```

### SLS Collection
The SLS collector never collects every SLS in the cluster. The SLS to collect is chosen in this order:

1. **`--sls-namespaces`**: if set, exactly those namespaces are collected (each must contain a `LicenseService`).
2. **The SLS bound to the MAS instances**: otherwise the `SlsCfg` in each MAS instance's core namespace is used to find its SLS. The instances are those in `--mas-instance-ids`, or every MAS instance in the cluster when it is not set.
3. **Neither finds an SLS**: an error is logged that no `LicenseService` was found bound to the MAS instance(s), and no SLS is collected. The other collectors still run.

```bash
# Only the SLS used by inst1, other SLS instances on the cluster are not collected
uvx mas-cli must-gather -d /mnt/home/must-gather --collectors mas,sls --mas-instance-ids "inst1"

# Explicitly target an SLS, for example one that is not bound to a MAS instance in this cluster
uvx mas-cli must-gather -d /mnt/home/must-gather --collectors sls --sls-namespaces "ibm-sls"
```

If only some of the requested instances have an SLS in the cluster, those are collected and a warning is logged for the others. An SLS that is external to the cluster cannot be collected.

!!! note
    These options limit the content collected, but they are not a security boundary. On multi-tenant clusters, run the must-gather with an account scoped to the namespaces that tenant is permitted to see.

### Containerized Execution
You can also run the must-gather in a containerized environment:

Using Docker:

```bash
docker run --rm -v /~:/mnt/home:z quay.io/ibmmas/cli /bin/bash -c "oc login --token=sha256~XFnSk...fc8U --server=https://api.<openshift domain>:6443/ --insecure-skip-tls-verify; mas must-gather -d /mnt/home/must-gather"
```

Or using Podman:

```bash
podman run --rm -v /data:/mnt/home:z quay.io/ibmmas/cli /bin/bash -c "oc login --token=sha256~XFnSk...fc8U --server=https://api.<openshift domain>:6443/ --insecure-skip-tls-verify; mas must-gather -d /mnt/home/must-gather"
```
