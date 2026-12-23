#!/bin/bash
# Create or update the test workload stack (cid-test-workload.yaml and its nested stacks).
#
#   test/workload-stacks/deploy-workload.sh [ParameterKey=Name,ParameterValue=Value ...]
#
# Uses test/test-harness.config.yaml for the AWS profile and region of the data collection account,
# workload_stack (stack name, default cid-workloads-for-testing), workload_preset (default all) and stack_tags.
# Templates go to s3://cid-<account>-test/workload-stacks/, the bucket run-test-from-scratch.sh uses,
# which is created (private) if it does not exist. Extra arguments are passed as stack parameters.
# shellcheck disable=SC2086

set -u
here=$(cd "$(dirname "$0")" && pwd)
WORKLOAD_STACK=""
WORKLOAD_PRESET="all"
STACK_TAGS=""
. "$here/../python-env.sh" || exit 1
harness_cfg=$(cd "$here/.." && "$PYTHON" test_harness_config.py) || exit 1
eval "$harness_cfg"
stack=${WORKLOAD_STACK:-cid-workloads-for-testing}
account_id=$(aws sts get-caller-identity --query Account --output text) || exit 1
region=${AWS_REGION:-${AWS_DEFAULT_REGION:-$(aws configure get region)}}
region=${region:-us-east-1}
bucket=cid-$account_id-test

if ! aws s3api head-bucket --bucket "$bucket" 2>/dev/null; then
    echo "Creating template bucket $bucket in $region"
    if [ "$region" = "us-east-1" ]; then
        aws s3api create-bucket --bucket "$bucket" --region "$region" >/dev/null || exit 1
    else
        aws s3api create-bucket --bucket "$bucket" --region "$region" --create-bucket-configuration LocationConstraint="$region" >/dev/null || exit 1
    fi
    aws s3api put-public-access-block --bucket "$bucket" \
        --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
fi
aws s3 cp "$here/" "s3://$bucket/workload-stacks/" --recursive --exclude '*' --include '*.yaml' --only-show-errors || exit 1

base="https://$bucket.s3.amazonaws.com/workload-stacks"
params=(ParameterKey=NestedTemplateBaseUrl,ParameterValue=$base)
if aws cloudformation describe-stacks --stack-name "$stack" >/dev/null 2>&1; then
    action=update
    # keep every other parameter as it is
    for key in $(aws cloudformation describe-stacks --stack-name "$stack" --query 'Stacks[0].Parameters[].ParameterKey' --output text); do
        [ "$key" = NestedTemplateBaseUrl ] && continue
        printf '%s\n' "$@" | grep -q "ParameterKey=$key," && continue
        params+=("ParameterKey=$key,UsePreviousValue=true")
    done
else
    action=create
    params+=(ParameterKey=Preset,ParameterValue=$WORKLOAD_PRESET)
fi
[ $# -gt 0 ] && params+=("$@")

echo "$action $stack in account $account_id, $region"
out=$(aws cloudformation $action-stack --stack-name "$stack" --template-url "$base/cid-test-workload.yaml" \
    --capabilities CAPABILITY_IAM CAPABILITY_NAMED_IAM --parameters "${params[@]}" ${STACK_TAGS:+--tags $STACK_TAGS} 2>&1)
if [ $? -ne 0 ]; then
    if [[ "$out" == *"No updates are to be performed"* ]]; then echo "No changes"; exit 0; fi
    echo "$out"; exit 1
fi
aws cloudformation wait stack-$action-complete --stack-name "$stack"
status=$(aws cloudformation describe-stacks --stack-name "$stack" --query 'Stacks[0].StackStatus' --output text)
echo "$stack: $status"
if [[ "$status" != *_COMPLETE ]] || [[ "$status" == *ROLLBACK* ]]; then
    aws cloudformation describe-stack-events --stack-name "$stack" \
        --query "StackEvents[?contains(ResourceStatus,'FAILED')].[LogicalResourceId,ResourceStatusReason]" --output text | head -20
    exit 1
fi
aws cloudformation describe-stacks --stack-name "$stack" --query 'Stacks[0].Outputs[].[OutputKey,OutputValue]' --output text
