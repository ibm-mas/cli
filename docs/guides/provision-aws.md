Provision OpenShift on AWS
===============================================================================

Overview
-------------------------------------------------------------------------------
The MAS CLI provides automated provisioning of self-managed Red Hat OpenShift Container Platform clusters on Amazon Web Services (AWS) using Installer Provisioned Infrastructure (IPI).

With IPI, the installer automates all infrastructure provisioning in your AWS account, including VPC creation, subnets, route tables, internet gateways, load balancers, security groups, and EC2 instances for both control plane and worker nodes.

!!! note
    This guide covers self-managed OpenShift on AWS using IPI. For Red Hat OpenShift Service on AWS (ROSA), see [provision-rosa](provision-rosa.md).


Preparation
-------------------------------------------------------------------------------

### AWS Account and IAM Credentials
You must have an active AWS account with programmatic access. An IAM user or role with permissions to create networking, compute, storage, and IAM resources is required.

- **AWS Access Key ID** (`AWS_ACCESS_KEY_ID`)
- **AWS Secret Access Key** (`AWS_SECRET_ACCESS_KEY`)

Ensure the IAM user has the extensive permissions required by OpenShift IPI on AWS, including VPC, EC2, ELB, Route 53, and IAM management.

!!! warning
    Treat your AWS credentials as passwords. Never commit them to source control or share them publicly.

### Red Hat Pull Secret
An OpenShift pull secret from Red Hat is required to authenticate against Red Hat container registries during installation:

1. Log in to [Red Hat Hybrid Cloud Console](https://console.redhat.com/openshift/install/pull-secret)
2. Download or copy the pull secret to a local JSON file (e.g. `~/.pull-secret.json`)

### Route 53 Base Domain
OpenShift IPI requires a configured public Route 53 hosted zone:

- **Base Domain** (`IPI_BASE_DOMAIN`) - The public domain name configured in Route 53 (e.g., `example.com`, `buyermas4aws.com`)
- The installer will automatically manage the required DNS records under `<cluster-name>.<base-domain>`

### OpenShift Version Selection
Specify the OpenShift version to install (e.g., `latest-4.22`, `latest-4.16`). Refer to the [MAS system requirements](https://www.ibm.com/docs/en/mas-cd/continuous-delivery) for version compatibility.


Cluster Configuration
-------------------------------------------------------------------------------

### Standard Topology (High Availability)
By default, the IPI installer provisions a highly available cluster with:

- **3 Control Plane (Master) Nodes** - Replicas for control plane high availability
- **3 Compute (Worker) Nodes** - Recommended for high availability of MAS workloads

### Single Node OpenShift (SNO)
For development, evaluation, or lightweight edge scenarios, you can enable Single Node OpenShift (`-s true` / `SNO_MODE=true`):

- **1 Control Plane Node** (combined control plane and worker)
- **0 Dedicated Compute Nodes**
- **250 GB Root Volume** allocated for the single node

### Storage
The provisioner does not configure any additional storage beyond the storage classes that OpenShift creates by default on AWS. Use `oc get storageclass` after provisioning to see what is available. Some MAS applications require ReadWriteMany (RWX) storage, which you must configure separately after provisioning.


Provisioning Modes
-------------------------------------------------------------------------------

!!! warning "Keep your cluster configuration files"
    Provisioning saves the cluster's configuration files in `/opt/app-root/src/masconfig/sno/config/<cluster-name>/` inside the container. You need these files to uninstall the cluster later with `openshift-install destroy cluster`.

    The container is deleted when it exits (`--rm`), which also deletes these files. The examples below mount `~/masconfig` from your host so the files are kept. Back up this directory and keep it for the lifetime of the cluster.

### Interactive Mode
Interactive mode guides you through the provisioning process with prompts for all configuration options.

```bash
mkdir -p ~/masconfig
docker run -ti --rm --pull always \
  -v ~/.pull-secret.json:/tmp/pull-secret.json:ro \
  -v ~/masconfig:/opt/app-root/src/masconfig \
  quay.io/ibmmas/cli mas provision-aws
```

The interactive session will:

1. Prompt for AWS Access Key ID and Secret Access Key
2. Request Red Hat Pull Secret file path
3. Request cluster name, AWS region, and base domain
4. Prompt whether to configure Single Node OpenShift (SNO)
5. Select the OpenShift version from a menu (4.16 to 4.22, default 4.22) or enter a version directly
6. Display a summary and request confirmation

When using the volume mount shown above, enter `/tmp/pull-secret.json` as the pull secret file path.

### Non-Interactive Mode
Non-interactive mode is ideal for automation and CI/CD pipelines. All required parameters must be provided via command-line arguments or environment variables.

```bash
export AWS_ACCESS_KEY_ID=your-access-key-id
export AWS_SECRET_ACCESS_KEY=your-secret-access-key #pragma: allowlist secret
export IPI_PULL_SECRET_FILE=/tmp/pull-secret.json
export IPI_REGION=us-east-1
export IPI_BASE_DOMAIN=example.com
export CLUSTER_NAME=mas-aws-cluster
export OCP_VERSION=latest-4.22

mkdir -p ~/masconfig
docker run -ti --rm --pull always \
  -v ~/.pull-secret.json:/tmp/pull-secret.json:ro \
  -v ~/masconfig:/opt/app-root/src/masconfig \
  quay.io/ibmmas/cli mas provision-aws \
  -a $AWS_ACCESS_KEY_ID \
  -k $AWS_SECRET_ACCESS_KEY \
  -c $CLUSTER_NAME \
  -v $OCP_VERSION \
  -r $IPI_REGION \
  -d $IPI_BASE_DOMAIN \
  -f $IPI_PULL_SECRET_FILE \
  --no-confirm
```

For Single Node OpenShift (SNO), add `-s true`:

```bash
docker run -ti --rm --pull always \
  -v ~/.pull-secret.json:/tmp/pull-secret.json:ro \
  -v ~/masconfig:/opt/app-root/src/masconfig \
  quay.io/ibmmas/cli mas provision-aws \
  -a $AWS_ACCESS_KEY_ID \
  -k $AWS_SECRET_ACCESS_KEY \
  -c mas-aws-sno \
  -v latest-4.22 \
  -r us-east-1 \
  -d example.com \
  -f /tmp/pull-secret.json \
  -s true \
  --no-confirm
```


Command Reference
-------------------------------------------------------------------------------

### AWS Credentials
- `-a, --accesskeyid AWS_ACCESS_KEY_ID` - AWS Access Key ID (required)
- `-k, --secretkey AWS_SECRET_ACCESS_KEY` - AWS Secret Access Key (required)

### Cluster Configuration
- `-c, --cluster-name CLUSTER_NAME` - Name of the cluster to be provisioned (required)
- `-v, --ocp-version OCP_VERSION` - OpenShift version to install, e.g., `latest-4.22`, `latest-4.16` (required)

### IPI Configuration
- `-r, --region-name IPI_REGION` - AWS region for the cluster, e.g., `us-east-1`, `us-east-2` (required)
- `-d, --domain-name IPI_BASE_DOMAIN` - Route 53 base domain, e.g., `example.com` (required)
- `-f, --secret-file IPI_PULL_SECRET_FILE` - Path to the Red Hat pull secret file (required)

### Single Node OpenShift
- `-s, --single-node SNO_MODE` - Enable single-node OpenShift mode (`true` or `false`, default: `false`)

### Other Options
- `--no-confirm` - Provision the cluster without prompting for confirmation
- `-h, --help` - Display help message


Post-Provisioning Steps
-------------------------------------------------------------------------------

### Accessing Your Cluster
When provisioning completes, the CLI connects to the new cluster and prints the OpenShift web console URL. You can retrieve it again with:

```bash
# Retrieve console route
oc -n openshift-console get route console -o=jsonpath='{.spec.host}'
```

### Verifying Cluster Health
Check that all nodes are ready:

```bash
oc get nodes
```

Verify default storage classes are available:

```bash
oc get storageclass
```

### Next Steps
With your AWS OpenShift cluster provisioned, you can proceed to:

- [Install MAS](install.md)
