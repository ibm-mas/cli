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

Tip
-------------------------------------------------------------------------------
You can view the effective permissions of the MAS service accounts in specific namespaces using `oc auth` as below:

```bash
oc auth can-i --list --as=system:serviceaccount:mas-${MAS_INSTANCE_ID}-pipelines:mas-${MAS_INSTANCE_ID}-install-pipeline -n openshift-marketplace

oc auth can-i --list --as=system:serviceaccount:mas-${MAS_INSTANCE_ID}-pipelines:mas-${MAS_INSTANCE_ID}-install-user -n openshift-marketplace
```
