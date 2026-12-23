#!/bin/bash
# shellcheck disable=SC2034,SC2086,SC2181
# see ../CONTRIBUTION.md


PREFIX="CID-DC-"
BUCKET_PREFIX="cid-data-"
MGMT_PROFILES=""
# optional test-harness.config.yaml next to this script: prefixes, AWS profiles, region, management accounts
. "$(dirname "$0")/python-env.sh" || exit 1
harness_cfg=$("$PYTHON" "$(dirname "$0")/test_harness_config.py") || exit 1
eval "$harness_cfg"
account_id=$(aws sts get-caller-identity --query "Account" --output text)
bucket=cid-$account_id-test
export bucket

# Teardown mode: delete all stacks and clean up
if [ "$1" = "--teardown" ]; then
    echo "Tearing down all CID stacks..."
    BUCKET_NAME="${BUCKET_PREFIX}${account_id}"

    # Empty data bucket (including versioned objects)
    echo "Emptying bucket $BUCKET_NAME..."
    "$PYTHON" -c "
import boto3
s3 = boto3.resource('s3')
try:
    s3.Bucket('$BUCKET_NAME').object_versions.delete()
    print('Bucket emptied')
except Exception as e:
    print(f'Bucket cleanup: {e}')
" 2>/dev/null

    # Delete stacks one at a time: summarization imports the data collection stack's bucket export, so the
    # data collection stack can only be deleted after it (retry with --retain-resources if DELETE_FAILED)
    for stack in "${PREFIX}SupportCaseSummarizationStack" "${PREFIX}OptimizationDataCollectionStack" "${PREFIX}OptimizationDataReadPermissionsStack"; do
        echo "Deleting $stack..."
        aws cloudformation delete-stack --stack-name "$stack" 2>/dev/null
        echo "Waiting for $stack to delete..."
        aws cloudformation wait stack-delete-complete --stack-name "$stack" 2>/dev/null
        # Retry with --retain-resources if stuck
        status=$(aws cloudformation describe-stacks --stack-name "$stack" --query "Stacks[0].StackStatus" --output text 2>/dev/null)
        if [ "$status" = "DELETE_FAILED" ]; then
            echo "$stack DELETE_FAILED, retrying with skip..."
            failed=$(aws cloudformation describe-stack-resources --stack-name "$stack" \
                --query "StackResources[?ResourceStatus=='DELETE_FAILED'].LogicalResourceId" --output text 2>/dev/null)
            aws cloudformation delete-stack --stack-name "$stack" --retain-resources $failed 2>/dev/null
            aws cloudformation wait stack-delete-complete --stack-name "$stack" 2>/dev/null
        fi
        echo "$stack deleted"
    done

    # Read permissions in management accounts from the config (none without a config file)
    for profile in $MGMT_PROFILES; do
        echo "Deleting ${PREFIX}OptimizationDataReadPermissionsStack in profile $profile..."
        aws cloudformation delete-stack --profile "$profile" --stack-name "${PREFIX}OptimizationDataReadPermissionsStack" 2>/dev/null
        aws cloudformation wait stack-delete-complete --profile "$profile" --stack-name "${PREFIX}OptimizationDataReadPermissionsStack" 2>/dev/null
    done

    # Clean up Glue database
    echo "Deleting Glue database optimization_data..."
    aws glue delete-database --name optimization_data 2>/dev/null

    echo "Teardown complete"
    exit 0
fi

# create the CFN template bucket if it does not exist yet
region=${AWS_DEFAULT_REGION:-$(aws configure get region)}
region=${region:-us-east-1}
if ! aws s3api head-bucket --bucket "$bucket" 2>/dev/null; then
    echo "Creating template bucket $bucket in $region"
    if [ "$region" = "us-east-1" ]; then
        aws s3api create-bucket --bucket "$bucket" --region "$region"
    else
        aws s3api create-bucket --bucket "$bucket" --region "$region" \
            --create-bucket-configuration LocationConstraint="$region"
    fi
fi

# build lambda layers
./data-collection/utils/layer-utils/boto3-layer-build.sh || { echo "ERROR: boto3 layer build failed"; exit 1; }
./data-collection/utils/layer-utils/common-layer-build.sh || { echo "ERROR: common layer build failed"; exit 1; }

# upload files
./data-collection/utils/upload.sh "$bucket"

# --deploy-only (used by pr-test.sh for a rebaseline): deploy the stacks of this checkout, no tests
if [ "${1:-}" = "--deploy-only" ]; then
    "$PYTHON" "$(dirname "$0")/baseline.py" deploy
    exit $?
fi

# pre_test_lambda / post_test_lambda from the config. The post one runs on every exit from here on (failure and
# Ctrl-C included), so whatever the pre one started is shut down.
harness_dir=$(cd "$(dirname "$0")" && pwd)
post_test() {
    rc=$?
    "$PYTHON" "$harness_dir/hooks.py" post || { echo "ERROR: post-test Lambda failed; test resources may still be running"; rc=1; }
    exit $rc
}
[ -n "${POST_TEST_LAMBDA:-}" ] && trap post_test EXIT
if [ -n "${PRE_TEST_LAMBDA:-}" ]; then
    "$PYTHON" "$harness_dir/hooks.py" pre || { echo "ERROR: pre-test Lambda failed; the test was not run"; exit 1; }
fi

# run test
"$PYTHON" "$(dirname "$0")/test_from_scratch.py" "$@"
