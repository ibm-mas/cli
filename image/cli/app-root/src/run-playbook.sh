#!/bin/bash

if [ -e "/workspace/additional-configs" ]; then
  cp /workspace/additional-configs/* /workspace/configs/
fi

if [ -e "/workspace/entitlement/entitlement.lic" ]; then
  cp /workspace/entitlement/entitlement.lic /workspace/configs/entitlement.lic
fi

source /opt/app-root/src/env.sh

# Useful for debugging permission issues
# oc whoami
# oc auth can-i --list

python3 /opt/app-root/src/register-start.py

# Capture the playbook name for notification
PLAYBOOK_NAME="$1"

# Send Slack start notification if configured
if [ -n "$SLACK_CHANNEL" ] && { [ -n "$SLACK_TOKEN" ] || [ -n "$IBM_SECRETS_MANAGER_INSTANCE_ID" ]; }; then
  python3 /opt/app-root/bin/mas-devops-notify-slack \
    --action ansible-start \
    --task-name "$DEVOPS_SUITE_NAME" \
    --pipeline-name "${PIPELINERUN_NAME:-unknown}" \
    --instance-id "${DEVOPS_ENVIRONMENT:-}" \
    --namespace "${PIPELINE_NAMESPACE:-}" || true
  echo "# ----------------- Sending Start Notification Suite: $DEVOPS_SUITE_NAME | pipeline: $PIPELINE_NAME($PIPELINERUN_NAME) | Instance id: $DEVOPS_ENVIRONMENT -------------------- #"
fi

ansible-playbook ibm.mas_devops."$@"
rc=$?

# Send Slack completion notification if configured
if [ -n "$SLACK_CHANNEL" ] && { [ -n "$SLACK_TOKEN" ] || [ -n "$IBM_SECRETS_MANAGER_INSTANCE_ID" ]; }; then
  python3 /opt/app-root/bin/mas-devops-notify-slack \
    --action ansible-complete \
    --rc $rc \
    --task-name "$DEVOPS_SUITE_NAME" \
    --pipeline-name "${PIPELINERUN_NAME:-unknown}" \
    --instance-id "${DEVOPS_ENVIRONMENT:-}" \
    --namespace "${PIPELINE_NAMESPACE:-}" || true
  echo "# ----------------- Sending Start Notification Suite: $DEVOPS_SUITE_NAME | pipeline: $PIPELINE_NAME($PIPELINERUN_NAME) | Instance id: $DEVOPS_ENVIRONMENT -------------------- #"
fi

python3 /opt/app-root/src/save-junit-to-mongo.py
exit $rc
