Minimal RBAC for MAS
===============================================================================

Disclaimer
-------------------------------------------------------------------------------
Minimal RBAC support is being expanded to cover more MAS CLI operations. This page documents minimal RBAC for `mas install`, `mas upgrade`, and `mas must-gather`; guidance for update will be added as that work is completed:

- [#1472 Create minimal RBAC for update](https://github.com/ibm-mas/cli/issues/1472) — in progress

Introduction
-------------------------------------------------------------------------------
By default the MAS CLI is expected to be ran with the **cluster-admin** ClusterRole, and the pipelines it launches will run under an automatically created service account that is granted the same ClusterRole.

Some customers may wish to work with MAS under a more restricted access level. To achieve this, the CLI supports an optional `--service-account` parameter denoting the service account to use instead of creating one and assigning it cluster-admin permissions.

Install
-------------------------------------------------------------------------------
The minimal permissions required to run `mas install` are captured in the [/rbac/install](https://github.com/ibm-mas/cli/tree/master/rbac/install) under separate **user** and **pipeline** folders. The RBAC definitions here can be used as a starting point to build the exact permissions for the user and service account you wish to run the install with, or can be used as-is.

When used as-is they will result in two service accounts being created:

- `mas-{{mas_instance_id}}-user`
- `mas-{{mas_instance_id}}-pipeline`

The **user account** provides the minimum permissions to successfully run the `mas install` command. The **pipeline account** provides the exact permissions required by the pipeline that will be started on the cluster to perform the install.

All **Roles**, **RoleBindings**, **ClusterRoles**, and **ClusterRoleBindings** are prefixed `mas:{{mas_instance_id}}:install-pipeline` or `mas:{{mas_instance_id}}:install-user`.

!!! important
    The current minimal install RBAC supports only the default namespaces for MAS and its dependencies. Do not specify custom namespaces for dependencies when using this mode. If your installation requires custom dependency namespaces, use the standard install RBAC setup instead.


### Use `mas setup-rbac` to apply minimal RBAC

The `mas setup-rbac` command creates the minimal install RBAC resources for a MAS instance. Run it as a cluster administrator. Replace `{{mas_instance_id}}` in the examples with your MAS instance ID:

```bash
oc login --token <cluster-admin-token> --server https://myocp.net
mas setup-rbac --mas-instance-id {{mas_instance_id}}
```

The command creates these service accounts in the `mas-{{mas_instance_id}}-pipelines` namespace:

- `mas-{{mas_instance_id}}-install-user` — use this account to run `mas install`.
- `mas-{{mas_instance_id}}-install-pipeline` — used by the install pipeline; pass it to `mas install` with `--service-account`.

If the installation includes AI Service, prepare its RBAC as well by passing its instance ID:

```bash
mas setup-rbac --mas-instance-id {{mas_instance_id}} --aiservice-instance-id {{aiservice_instance_id}}
```

**Note:** Use the same AI Service instance ID for `--aiservice-instance-id` when running `mas install`.

After RBAC is prepared, log in as the install user service account and run `mas install`. Include the other options required for your environment, such as catalog version, entitlement key, storage classes, and license:

```bash
oc login --token <install-user-token> --server https://myocp.net

mas install \
  --mas-instance-id {{mas_instance_id}} \
  --mas-workspace-id masdev \
  --mas-workspace-name Workspace \
  --accept-license \
  --service-account mas-{{mas_instance_id}}-install-pipeline
```

Keep the MAS instance ID consistent between `mas setup-rbac` and `mas install`. The installer's token is for `mas-{{mas_instance_id}}-install-user`; `--service-account` identifies the pipeline account created by the setup command. Run `mas setup-rbac --help` for all available options.

### Apply the RBAC manifests manually

To directly use these definitions you will want to use **kustomize** and **[jinja](https://github.com/kpfleming/jinjanator)**, following the steps below. Note the `--service-account` flag passed to the CLI to inform it not to set up the default pipeline RBAC:

```bash
MAS_INSTANCE_ID={{mas_instance_id}}
export SERVER=https://myocp.net
# Install the minimal RBAC for the MAS install (as OpenShift administrator)
oc login --token xxx --server=$SERVER
export mas_instance_id=$MAS_INSTANCE_ID
kustomize build rbac/install > rbac-install.yaml
jinjanate rbac-install.yaml | oc apply -f -

# If installing AI Service, also apply its RBAC (as OpenShift administrator)
export aiservice_instance_id={{aiservice_instance_id}}
jinjanate rbac/install/pipeline/aiservice.yaml | oc apply -f -

# Get the access token for the user
export INSTALL_TOKEN=$(oc -n mas-${MAS_INSTANCE_ID}-pipelines get secret mas-${MAS_INSTANCE_ID}-install-token -o jsonpath="{.data.token}" | base64 -d)
echo $INSTALL_TOKEN

# Login to the cluster (as MAS install user service account)
oc login --token $INSTALL_TOKEN --server $SERVER

# Install MAS (using IBMCloud storage classes)
docker run -ti --rm -v ~:/mnt/home --pull always quay.io/ibmmas/cli:@@CLI_LATEST_VERSION@@ bash -c "
  oc login --token $INSTALL_TOKEN --server=$SERVER &&
  mas install --mas-catalog-version @@MAS_LATEST_CATALOG@@ --ibm-entitlement-key $IBM_ENTITLEMENT_KEY \
    --mas-channel 9.2.x --mas-instance-id ${MAS_INSTANCE_ID} --mas-workspace-id masdev --mas-workspace-name Workspace \
    --storage-class-rwo ibmc-block-gold --storage-class-rwx ibmc-file-gold-gid \
    --storage-pipeline ibmc-file-gold-gid --storage-accessmode ReadWriteMany \
    --license-file /mnt/home/entitlement.lic \
    --contact-email email@uk.ibm.com --contact-firstname David --contact-lastname Parker \
    --accept-license --no-confirm --service-account mas-${MAS_INSTANCE_ID}-install-pipeline
  "
```

Upgrade
-------------------------------------------------------------------------------
The minimal permissions required to run `mas upgrade` are captured in [/rbac/upgrade](https://github.com/ibm-mas/cli/tree/master/rbac/upgrade) under separate **user** and **pipeline** folders.

When applied, two service accounts are created in the `mas-{{mas_instance_id}}-pipelines` namespace:

- `mas-{{mas_instance_id}}-upgrade-user` — use this account to run `mas upgrade`.
- `mas-{{mas_instance_id}}-upgrade-pipeline` — used by the upgrade pipeline; pass it to `mas upgrade` with `--service-account`.

All **Roles**, **RoleBindings**, **ClusterRoles**, and **ClusterRoleBindings** are prefixed `mas:{{mas_instance_id}}:upgrade-pipeline` or `mas:{{mas_instance_id}}:upgrade-user`.

### Use `mas setup-rbac` for upgrade

Run `mas setup-rbac` with `--action upgrade` as a cluster administrator:

```bash
oc login --token <cluster-admin-token> --server https://myocp.net
mas setup-rbac --mas-instance-id {{mas_instance_id}} --action upgrade
```

When upgrading an existing MAS 9.0.x instance where Manage is not installed, `mas setup-rbac --action upgrade` automatically detects this and applies the additional Manage Foundation RBAC required during the upgrade path.

If the cluster also has IBM Cloud File storage classes (`ibmc-file*` or `ibmc-vpc-file*`, so only on IBM Cloud Red Hat OpenShift), Db2 needs the `ibm-registry` secret and the `norootsquash` DaemonSet in `kube-system`. In that case `mas setup-rbac` also applies the Db2 norootsquash RBAC, which can create secrets and DaemonSets in `kube-system` but can only read and change those two objects. Creating an object cannot be limited to a name in Kubernetes, so the `create` permission applies to every secret and DaemonSet name in `kube-system`.

After RBAC is prepared, log in as the upgrade user service account and run `mas upgrade`:

```bash
UPGRADE_TOKEN=$(oc -n mas-{{mas_instance_id}}-pipelines get secret mas-{{mas_instance_id}}-upgrade-token -o jsonpath="{.data.token}" | base64 -d)
oc login --token $UPGRADE_TOKEN --server https://myocp.net

mas upgrade \
  --mas-instance-id {{mas_instance_id}} \
  --mas-channel 9.2.x \
  --accept-license \
  --service-account mas-{{mas_instance_id}}-upgrade-pipeline
```

Must-Gather
-------------------------------------------------------------------------------
The minimal permissions required to run `mas must-gather` are captured in [/rbac/must-gather](https://github.com/ibm-mas/cli/tree/master/rbac/must-gather).

When applied, a service account and long-lived token secret are created in the `mas-{{mas_instance_id}}-pipelines` namespace:

- `mas-{{mas_instance_id}}-must-gather-user` — use this account to run `mas must-gather`.

### Use `mas setup-rbac` for must-gather

Run `mas setup-rbac` with `--action must-gather` as a cluster administrator:

```bash
oc login --token <cluster-admin-token> --server https://myocp.net
mas setup-rbac --mas-instance-id {{mas_instance_id}} --action must-gather
```

After RBAC is prepared, log in as the must-gather user service account and run `mas must-gather`:

```bash
MUST_GATHER_TOKEN=$(oc -n mas-{{mas_instance_id}}-pipelines get secret mas-{{mas_instance_id}}-must-gather-token -o jsonpath="{.data.token}" | base64 -d)
oc login --token $MUST_GATHER_TOKEN --server https://myocp.net

mas must-gather --mas-instance-ids {{mas_instance_id}}
```

By default the account can only read the MAS instance, plus the cluster-wide objects that must-gather needs to discover the rest. The other namespaces are opt-in, because they are shared with other MAS instances or are not known in advance:

```bash
# Also collect the dependencies in their default namespaces (SLS, Db2, MongoDB, Kafka, Grafana, cert-manager, CP4D, RHOAI and mas-pipelines)
mas setup-rbac --mas-instance-id {{mas_instance_id}} --action must-gather --include-dependencies

# Also collect an AI Service instance
mas setup-rbac --mas-instance-id {{mas_instance_id}} --action must-gather --aiservice-instance-id {{aiservice_instance_id}}

# Also collect other namespaces, for example a dependency installed in a non-default namespace or the tenant namespaces of AI Service.
# Use the same list for 'mas must-gather --extra-namespaces'
mas setup-rbac --mas-instance-id {{mas_instance_id}} --action must-gather --extra-namespaces db2u-custom,tenant1
```

Namespaces that do not exist are skipped. The options can be combined and the command can be run again to add namespaces.

### What the must-gather permissions cover

The permissions are scoped to a single MAS instance, which is the purpose of minimal RBAC. `mas setup-rbac` does not support a list of instance IDs for must-gather, so run it once per instance, or use a cluster administrator account to collect all the instances of a cluster. Always pass `--mas-instance-ids` when running `mas must-gather` with this service account.

- **Always:** read only access to the core, application and pipelines namespaces of the instance, including `pods/exec` for the network tests and the reconcile logs, and to `openshift-marketplace`.
- **Cluster wide, read only:** namespaces, nodes, CRDs, OLM package manifests, cluster RBAC, mirror and machine configuration (the latter two only for airgapped clusters), and the dependency resources used to discover the namespaces to collect (Db2, Kafka, MongoDB, Grafana, cert-manager, SLS, Cloud Pak for Data, Red Hat OpenShift AI, Service Mesh, AI Service). Pods are not readable outside the namespaces listed here.
- **`--include-dependencies`:** the default namespaces of SLS (`ibm-sls` and `sls-{{mas_instance_id}}`), Db2 (`db2u`), MongoDB (`mongoce`), Kafka (`strimzi`, `amq-streams`), Grafana (`grafana5`), cert-manager, Cloud Pak for Data, Red Hat OpenShift AI and `mas-pipelines`. The dependencies are shared by every MAS instance of the cluster, so the account can read all the pods, logs and secrets of these namespaces. Only the SLS namespaces allow `pods/exec`.
- **`--aiservice-instance-id`:** the `aiservice-<id>` and `aiservice-<id>-pipelines` namespaces.
- **`--extra-namespaces`:** the same read only access as the dependencies, without `pods/exec`, in each namespace you list.

Limits to be aware of:

- The account can read secrets, including their data. `mas must-gather` removes the data from what it writes, but the account itself can read it.
- Node descriptions do not list the pods scheduled on the node or the events of the node, because that needs read access to the pods and events of every namespace of the cluster.
- The Service Mesh namespaces that hold Istio Gateways and VirtualServices are found at run time, so only those custom resources are collected unless you list the namespaces with `--extra-namespaces`.
- Permissions that are not granted never stop `mas must-gather`: the affected resources are skipped and a warning is logged.

Tip
-------------------------------------------------------------------------------
You can view the effective permissions of the MAS service accounts in specific namespaces using `oc auth` as below:

```bash
oc auth can-i --list --as=system:serviceaccount:mas-${MAS_INSTANCE_ID}-pipelines:mas-${MAS_INSTANCE_ID}-install-pipeline -n openshift-marketplace

oc auth can-i --list --as=system:serviceaccount:mas-${MAS_INSTANCE_ID}-pipelines:mas-${MAS_INSTANCE_ID}-install-user -n openshift-marketplace
```
