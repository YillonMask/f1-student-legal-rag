#!/bin/bash
set -e

# Change to the terraform directory and apply
echo "Applying Terraform configuration..."
cd terraform
terraform init
terraform apply -auto-approve

# Get the instance IP and zone
INSTANCE_IP=$(terraform output -raw instance_ip)
ZONE=$(terraform output -raw instance_zone 2>/dev/null || echo "us-west1-b") # fallback to default if not outputted
echo "Instance provisioned with IP: $INSTANCE_IP"

# Navigate back to root
cd ..

# Wait for SSH to be available
echo "Waiting for SSH to be available on the instance..."
MAX_RETRIES=20
RETRY_COUNT=0
SSH_SUCCESS=0

while [ $RETRY_COUNT -lt $MAX_RETRIES ]; do
  if gcloud compute ssh root@rag-server --zone=$ZONE --project=836871223220 --command="echo 'SSH ready'" 2>/dev/null; then
    SSH_SUCCESS=1
    break
  fi
  echo "SSH not ready yet, waiting 10 seconds... ($((RETRY_COUNT + 1))/$MAX_RETRIES)"
  sleep 10
  RETRY_COUNT=$((RETRY_COUNT + 1))
done

if [ $SSH_SUCCESS -eq 0 ]; then
  echo "Failed to connect via SSH after multiple attempts. Please check instance status."
  exit 1
fi

# Sync the codebase to the remote instance (using . to include hidden files)
echo "Syncing codebase to the GCP instance..."
gcloud compute scp --recurse . root@rag-server:/root/ --zone=$ZONE --project=836871223220

# Run the deployment scripts via SSH
echo "Building and deploying the app on the remote instance..."
gcloud compute ssh root@rag-server --zone=$ZONE --project=836871223220 --command="cd /root && ./docker-startup build && ./docker-startup deploy-gpu"

echo "Deployment complete! The app should be accessible at http://$INSTANCE_IP/"
