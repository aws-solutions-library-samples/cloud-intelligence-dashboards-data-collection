#!/bin/bash
# shellcheck disable=SC2016,SC2086,SC2162
# This script can be used for release

export AWS_REGION=us-east-1
export STACK_SET_NAME=LayerBuckets
export CENTRAL_BUCKET=aws-managed-cost-intelligence-dashboards

code_path=$(git rev-parse --show-toplevel)/data-collection/deploy
version=v$(jq -r '.version' data-collection/utils/version.json)

# Build boto3 Lambda layer
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if ! "$SCRIPT_DIR/layer-utils/boto3-layer-build.sh"; then
  read -p "Layer build failed. Continue anyway? (y/N): " choice
  [[ "$choice" != [yY] ]] && { echo "Aborted."; exit 1; }
fi

# Build common Lambda layer. deploy-data-collection.yaml always creates
# CommonLayerVersion from this zip, so a release without it breaks every deploy.
if ! "$SCRIPT_DIR/layer-utils/common-layer-build.sh"; then
  echo "ERROR: common layer build failed. Aborted."; exit 1
fi

echo "sync to central bucket"
aws s3 sync $code_path/       s3://$CENTRAL_BUCKET/cfn/data-collection/
aws s3 sync $code_path/       s3://$CENTRAL_BUCKET/cfn/data-collection/$version/

echo "sync to regional bucket with version prefix"
aws cloudformation list-stack-instances \
  --stack-set-name $STACK_SET_NAME \
  --query 'Summaries[].[StackId,Region]' \
  --output text |
  while read stack_id region; do
    echo "sync to $region"
    bucket=$(aws cloudformation list-stack-resources --stack-name $stack_id \
      --query 'StackResourceSummaries[?LogicalResourceId == `LayerBucket`].PhysicalResourceId' \
      --region $region --output text)

    aws s3 sync $code_path/       s3://$bucket/cfn/data-collection/
    aws s3 sync $code_path/       s3://$bucket/cfn/data-collection/$version/ --delete
  done

echo 'Done'
