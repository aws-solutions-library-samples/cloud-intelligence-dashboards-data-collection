# CONTRIBUTION GUIDE

Before adding a new module or extending an existing one, read [MODULE_GUIDELINES.md](MODULE_GUIDELINES.md)
to decide where the data belongs and how to name the module.

# Development process

## Testing environment
You can test this lab in a dedicated account that preferably has the following assets:
* EC2 instances, running more than 14 days (for Compute Optimizer and CE Rightsizing)
* At least one EBS and one volume Snapshot
* At least one custom AMI created from one of the snapshots
* Activated Enterprise Support (for TA module)
* An RDS cluster or single instance
* An Amazon DocumentDB instance-based cluster with at least one instance (for the inventory `DocdbInstances` object)
* An ECS cluster with one service deployed ([wordpress](https://aws.amazon.com/blogs/containers/running-wordpress-amazon-ecs-fargate-ecs/) will work fine)
* A TransitGateway with at least one attachment
* AWS Organization with trusted access enabled (see [Activate trusted access with AWS Organizations](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/stacksets-orgs-activate-trusted-access.html))
* An S3 bucket to store the CloudFormation templates that deploy the infrastructure for the optimization data collection components

## Prerequisites for local environment

### General

* [cfn_nag_scan](https://github.com/stelligent/cfn_nag#installation)
* python3.9+
* `pip3 install -U boto3 pytest cfn-flip pylint checkov`
* Configured AWS credentials
* Install and configure [git-secrets](https://github.com/awslabs/git-secrets#installing-git-secrets)

## Testing

### AWS access credentials

For the purpose of testing, Python and shell scripts will make use of default AWS credentials setup in your ~/.aws folder.

Make sure you configure credentials for an organizations management account that will have the necessary permission to retrieve information from itself and other member accounts.

That account needs CloudFormation StackSets trusted access, once: `aws cloudformation activate-organizations-access`.

`aws configure` can be used to setup the AWS credentials in your local environment.

### Steps

1. (One time) Clone the project locally and install dependencies

```bash
git clone git@github.com:awslabs/cid-framework.git
cd cid-framework
pip3 install -U boto3 pytest cfn-flip pylint bandit cfn-lint checkov
```

Create a test bucket in test account. You can use any bucket. `run-test-from-scratch.sh` also creates this bucket automatically if it does not exist, so this step is optional.

```bash
export account_id=$(aws sts get-caller-identity --query "Account" --output text )
export bucket=cid-$account_id-test

aws s3api create-bucket --bucket $bucket
```

2. Check the quality of code:

Cloud Formation:
```bash
./utils/lint.sh
```

Pylint:
```bash
python3 ./utils/pylint.py
```


3. Upload the code to a bucket and run integration tests in your testing environment

```bash
./test/run-test-from-scratch.sh --no-teardown
```

The test will install stacks from scratch in a single account, then it will check the presence of Athena tables. After running tests, it will delete the stacks and all artifacts that are not deleted by CFN. You can avoid teardown by providing a flag `--no-teardown`.

To tear down all stacks and clean up without running tests:

```bash
./test/run-test-from-scratch.sh --teardown
```

### Separate accounts, test workload and pull requests

By default the test uses one account for everything. To test with a separate data collection account and
one or more management (payer) accounts, copy `test/test-harness-example.config.yaml` to
`test/test-harness.config.yaml` (gitignored) and set the AWS profiles, region and prefixes. Without that
file the test behaves as described above.

- `test/workload-stacks/deploy-workload.sh` deploys a small test workload (EC2, RDS, ECS, Bedrock and Kiro
  usage, and more) so the modules have something to collect. See [test/workload-stacks/README.md](../test/workload-stacks/README.md).
- `pre_test_lambda` / `post_test_lambda` in the config run Lambdas before and after the test, for example the
  workload manager to start and stop test resources.
- `test/pr-test.sh <branch>` or `test/pr-test.sh pr/<number>` runs the test against one branch or pull
  request in a temporary git worktree and writes a summary to `test/results/`.
- Steps, how to read a failure, and the safety rules: [.ai/specs/pr-testing/pr-testing.md](../.ai/specs/pr-testing/pr-testing.md).
  How to review a change against the project steering: [.ai/specs/pr-review/pr-review.md](../.ai/specs/pr-review/pr-review.md).

### Kiro User Activity module

The Kiro User Activity module is pull-based: its collector Lambda reads CSV reports from a source bucket instead of a Step Function. The test seeds a synthetic report for the current day and invokes the Lambda during setup. The source bucket defaults to `cid-dc-kiro-activity-<account_id>`; override it with the `KIRO_SOURCE_BUCKETS` environment variable (comma-separated) if your reports live elsewhere:

```bash
export KIRO_SOURCE_BUCKETS=my-kiro-bucket-111111111111,my-kiro-bucket-222222222222
```

To diagnose failures (check stack status, Step Function executions, Lambda errors, Glue crawlers):

```bash
./test/diagnose.sh         # last 60 minutes
./test/diagnose.sh 120     # last 2 hours
```

4. Create a merge request.


# Release process (CID Team only)
All Cloud Formation Templates are uploaded to buckets `aws-managed-cost-intelligence-dashboards*`.

```bash
./data-collection/utils/release.sh
```
