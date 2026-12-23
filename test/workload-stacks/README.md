# CID test workload stacks

> [!WARNING]
> **These stacks deploy live AWS resources that cost money.** Deploy them only if you need comprehensive
> integration testing. You do not need them to run the from-scratch test; without them, tests for modules with
> nothing to collect fail.
>
> Some charges continue until you delete the stack, including storage, snapshots, daily Bedrock calls and the
> ECR interface endpoints (about 15 USD a month when ECS is on). The default `Preset=all` turns on every module
> except WorkSpaces. See [How cost is kept down](#how-cost-is-kept-down).

CloudFormation templates that deploy the smallest set of AWS resources that gives each CID
data-collection module something to collect, so the from-scratch test (`test/run-test-from-scratch.sh`)
and the dashboards have real data in a test account.

| File | What it is |
|---|---|
| `cid-test-workload.yaml` | Parent stack: parameters, backup, budget, Resilience Hub, the manager Lambda and its schedules, the setup and teardown custom resources. Launch this one |
| `network.yaml` | Nested stack, created when a module needs a VPC: VPC, two private subnets (no internet gateway), security group, DB and cache subnet groups, ECR and S3 endpoints when ECS is on |
| `compute.yaml` | Nested stack, created when EC2, RDS, Aurora, DocumentDB, ECS or the inventory Lambda is on: those resources and the schedules that start and stop them |
| `ai-workload.yaml` | Nested stack, created only when Bedrock or Kiro is on: Bedrock usage generator, Bedrock log bucket and invocation logging, Kiro source bucket and synthetic reports |

Deploy it in a test account (the data collection account or a linked account), not in a payer you
care about. All templates are drafts: they pass `cfn-lint` but have not been fully deployed end to end.

## Deploying

All four files must be in the same S3 folder. Upload them, then launch the parent from that folder:

```bash
aws s3 cp test/workload-stacks/ s3://<bucket>/workload-stacks/ --recursive --exclude '*' --include '*.yaml'

aws cloudformation create-stack --stack-name cid-workloads-for-testing \
  --template-url https://<bucket>.s3.amazonaws.com/workload-stacks/cid-test-workload.yaml \
  --capabilities CAPABILITY_IAM CAPABILITY_NAMED_IAM \
  --parameters \
    ParameterKey=NestedTemplateBaseUrl,ParameterValue=https://<bucket>.s3.amazonaws.com/workload-stacks \
    ParameterKey=Preset,ParameterValue=custom \
    ParameterKey=EnableBedrockGenerator,ParameterValue=true \
    ParameterKey=EnableKiroSynthetic,ParameterValue=true
```

- `NestedTemplateBaseUrl` is always required: it is the folder the parent loads `network.yaml`, `compute.yaml`
  and `ai-workload.yaml` from. Use the folder URL: no trailing slash and no file name. A rule stops the
  deployment with an explanation if it is empty.
- The nested stacks show up as `cid-workloads-for-testing-NetworkStack-<id>`, `...-ComputeStack-<id>` and
  `...-AiWorkload-<id>`. Update and delete only the parent; CloudFormation handles the nested stacks.
- Start with `Preset=custom` and only the modules you need. `Preset=all` turns on everything below,
  including the paid-per-hour services in the weekly window and Resilience Hub.

## What is deployed

`Preset=all` deploys every row. `Preset=custom` deploys only the rows whose parameter is `true`.

| Parameter | CID module(s) fed | Resources | Lifetime |
|---|---|---|---|
| `EnableEc2` | inventory (EC2, EBS, ENI, snapshot, AMI), compute-optimizer | t4g.nano instance, 1 GiB gp3 volume; the manager adds one EBS snapshot and an AMI from it | Instance stopped outside the weekly window; volume, snapshot and AMI persist |
| `EnableRds` | inventory (RDS), rds-usage | RDS MySQL db.t4g.micro, 20 GiB, single-AZ, not public; one manual snapshot per week, last 2 kept | Stopped outside the window |
| `EnableAurora` | inventory (RDS clusters), rds-usage | Aurora MySQL Serverless v2 cluster, 0.5 to `AuroraMaxCapacity` ACU | Stopped outside the window |
| `EnableDocDb` | inventory (DocumentDB instances) | DocumentDB 5.0 instance-based cluster with one `db.serverless` instance, 0.5 to 1 DCU (about $0.04/hour at 0.5 DCU) | Stopped outside the window. Not in the backup selection |
| `EnableEcs` | ecs-chargeback | ECS cluster, Fargate service (0.25 vCPU, 512 MiB) | Service at 0 tasks outside the window |
| `EnableLambdaInventory` | inventory (Lambda) | One 128 MB Lambda invoked weekly | Persistent, idle |
| `EnableBackup` | backup | Backup vault, weekly plan, tag-based selection of the EC2/RDS/Aurora resources above | Recovery points deleted after 7 days |
| `EnableBudgets` | budgets | One monthly cost budget (25 USD) | Persistent, no charge |
| `EnableOpenSearch` | inventory (OpenSearch) | One t3.small.search domain, 10 GiB gp3 | Created at the start of the window, deleted at the end |
| `EnableElastiCache` | inventory (ElastiCache) | One cache.t4g.micro Valkey node (a one-node replication group: `CreateCacheCluster` does not accept Valkey) | Created and deleted each window |
| `EnableEks` | inventory (EKS) | EKS cluster, no nodes | Created and deleted each window |
| `EnableTransitGateway` | transit-gateway | Transit Gateway and one VPC attachment | Created and deleted each window |
| `EnableWorkSpaces` | inventory (WorkSpaces), workspaces-metrics | **Not included in `Preset=all`; set it to `true` explicitly. Experimental: on 2026-12-17 the WorkSpace went to state ERROR during provisioning in this private VPC (likely no internet route), and the stack update rolled back.** One Value Rocky 8 WorkSpace (80 GB root, 10 GB user) in AutoStop mode, assigned to an IAM Identity Center user in an account instance of Identity Center (Simple AD is closed to new customers); two private subnets in a secondary CIDR in WorkSpaces AZs (`WorkSpacesAzIds`). About 7.25 USD a month plus 0.18 USD per running hour | Started at the start of the window, stops itself after 60 minutes |
| `EnableResilienceHub` | resilience-hub | Resilience Hub app over the EC2 and RDS resources, one assessment per week | Persistent. Needs EC2 and RDS on |
| `EnableBedrockGenerator` | bedrock, Bedrock cost and usage | See [AI nested stack](#ai-nested-stack-ai-workloadyaml) | Persistent, calls on schedules |
| `EnableKiroSynthetic` | kiro-user-activity | See [AI nested stack](#ai-nested-stack-ai-workloadyaml) | Persistent, writes daily |

Always created, whatever the preset:

- **Manager Lambda** (`<ResourcePrefix>manager`), run by four weekly schedules (up, up retry, down, down retry).
  It creates and deletes the window-only resources, takes the EBS and RDS snapshots, registers the AMI,
  starts the weekly Resilience Hub assessment, opens and resolves the weekly support case (if
  `CreateSupportCase=true`) and tries to activate the cost allocation tags.
- **Setup custom resource**: at stack creation, opts the account in to Compute Optimizer (if
  `EnableComputeOptimizerOptIn=true`), then stops everything it just created so the schedules own it.
- **Teardown custom resource**: on stack delete, deletes the window-only resources, then the snapshots,
  AMI and recovery points the manager created, so the stack deletes cleanly.

### Network nested stack (`network.yaml`)

Created when EC2, RDS, Aurora, DocumentDB, ECS, ElastiCache, EKS or Transit Gateway is on. One VPC in `VpcCidr` with two
private subnets, no internet gateway, no NAT gateway and a security group with no inbound rules. Nothing in the
VPC gets a public IP or a route to the internet, so VPC Block Public Access (ingress or bidirectional) has
nothing to block. It adds the DB subnet group when RDS, Aurora or DocumentDB is on, and the cache subnet group when
ElastiCache is on. When ECS is on it also adds what Fargate needs to pull its image privately: an S3 gateway
endpoint limited to the ECR layer bucket (free) and `ecr.api` and `ecr.dkr` interface endpoints in subnet A
only (about 15 USD a month together), reachable only from the workload security group. The image itself comes
through an ECR pull-through cache rule for `public.ecr.aws` (prefix `<ResourcePrefix>ecr-public`, in
`compute.yaml`); the first pull creates repository `<ResourcePrefix>ecr-public/amazonlinux/amazonlinux`, which
the teardown deletes. The EKS cluster the manager creates has a private API endpoint only. Its outputs (VPC,
subnet and security group ids) go to the compute stack and to the manager Lambda, which creates the
window-only resources (OpenSearch, ElastiCache, EKS, Transit Gateway attachment) in that VPC.

### Compute nested stack (`compute.yaml`)

Created when EC2, RDS, Aurora, DocumentDB, ECS or the inventory Lambda is on. Holds the persistent resources from those
rows of the table above, and the **EventBridge Scheduler schedules** that start and stop EC2, RDS, Aurora, DocumentDB and
ECS directly, as "instance scheduling" (universal targets, no Lambda involved). The parent passes resolved
`true`/`false` flags, so `Preset` is decided once, in the parent. Its outputs (instance, volume, DB, cluster
and ECS ids) go to the manager Lambda. The Resilience Hub app maps this stack, because it holds the EC2 and
RDS instances.

### AI nested stack (`ai-workload.yaml`)

| | Bedrock (`EnableBedrockGenerator`) | Kiro (`EnableKiroSynthetic`) |
|---|---|---|
| Source bucket | `bedrock-logs-<account>-<region>` | `cid-dc-kiro-activity-<account>` |
| Why that name | Default `BEDROCK_SOURCE_BUCKETS` in the from-scratch test | Default `KIRO_SOURCE_BUCKETS` in the from-scratch test |
| Data | Real model-invocation logs under `AWSLogs/` at the bucket root | Synthetic user-activity CSVs under `kiro/AWSLogs/<account>/KiroLogs/user_report/...` |
| Generator | Lambda calling Amazon Nova models through 8 tagged application inference profiles and 6 tagged IAM roles, with a `user` session tag, on 6 schedules (weekday dev and prod, nightly finance, weekend, Wednesday burst, month start) | Lambda that backfills `KiroBackfillDays` days at creation, then rewrites the last 2 days each day at 02:10 UTC |
| Extra | Custom resource that turns on Bedrock model invocation logging (text only) to the bucket | Read grant for `KiroCollectorRoleArn` in the bucket policy |

Without this stack, the from-scratch test creates both source buckets itself (empty, private) so it can seed one Kiro report and the Bedrock test invocations. Those buckets then block this stack from being created, because it owns the same names. Deploy the workload stack before the first test run, or empty and delete the two buckets first.

- Bedrock invocation logging is a single setting per account and Region. If it already points somewhere
  else, it is left unchanged and the output `BedrockInvocationLoggingApplied` is `false`. On delete it is
  removed only if it still points at this bucket.
- Both buckets are private (public access blocked, TLS only, SSE-S3) and emptied on stack delete.
- Bucket names are fixed. The stack fails if a bucket with that name already exists, for example one
  created by hand for an earlier test run. The Kiro name has no Region, so Kiro can be on in only one
  Region per account.
- For tags to reach the CUR, turn on "Include caller identity (IAM principal) allocation data" in the CUR 2.0
  export (`EnableIAMPrincipalData` in `data-exports-aggregation.yaml`).

## Parameters

### What to deploy

| Parameter | Default | Description |
|---|---|---|
| `Preset` | `all` | `all`: every module. `custom`: only the `Enable*` parameters set to `true` |
| `Enable*` (one per row in [What is deployed](#what-is-deployed)) | `false` | Used with `Preset=custom` |
| `NestedTemplateBaseUrl` | empty | S3 folder URL holding `network.yaml`, `compute.yaml` and `ai-workload.yaml`. Required |
| `EnableComputeOptimizerOptIn` | `true` | Opt the account in to Compute Optimizer at stack creation |
| `KeepEc2Running` | `false` | `true` leaves the EC2 instance running all week. Compute Optimizer needs about 30 hours of metrics before it gives EC2 recommendations, which a 3-hour window never reaches |
| `CreateSupportCase` | `false` | Open and resolve one low-severity case per week. Needs Business support or higher |
| `ActivateCostAllocationTags` | `true` | Weekly, best effort: activate `division`, `application`, `env`, `user` (and `iamPrincipal/` variants). Works only in the management account, after each key has appeared in billing data; logs a failure elsewhere |

### Sizing

| Parameter | Default |
|---|---|
| `Ec2InstanceType` | `t4g.nano` (must be arm64; the AMI is arm64) |
| `RdsInstanceClass` | `db.t4g.micro` |
| `AuroraMaxCapacity` | `1` ACU (minimum is 0.5) |
| `EcsTaskCount` | `1` task during the window |
| `CacheNodeType` / `CacheNodeCount` | `cache.t4g.micro` / `1` |
| `OpenSearchInstanceType` / `OpenSearchInstanceCount` | `t3.small.search` / `1` |
| `BedrockCallScale` | `1`. Multiplier on every Bedrock schedule's call count: `0.1` for a trickle, `10` for a lot. Bedrock cost scales with it |

### Schedule

| Parameter | Default | What runs |
|---|---|---|
| `ScheduleTimezone` | `UTC` | Time zone for all schedules below |
| `UpSchedule` | `cron(0 6 ? * MON *)` | Start EC2, RDS, Aurora, DocumentDB, ECS; create the window-only resources; snapshots; assessment; support case |
| `UpRetrySchedule` | `cron(20 6 ? * MON *)` | Second pass for steps that need the first to finish (Transit Gateway attachment, RDS snapshot) |
| `BackupSchedule` | `cron(30 6 ? * MON *)` | AWS Backup job. Must fall inside the window |
| `DownSchedule` | `cron(0 9 ? * MON *)` | Stop everything, delete the window-only resources |
| `DownRetrySchedule` | `cron(40 9 ? * MON *)` | Second pass: delete the Transit Gateway once its attachment is gone, retry stops |

The start and stop schedules are in `compute.yaml`, built from these parameters. The Bedrock and Kiro
generator schedules are fixed in `ai-workload.yaml`.

### Names and tags

| Parameter | Default | Description |
|---|---|---|
| `ResourcePrefix` | `cid-test-` | Prefix for named resources (not the two source buckets) |
| `ShortName` | `cidtest` | Name of the OpenSearch domain, ElastiCache cluster and EKS cluster |
| `VpcCidr` | `10.250.0.0/24` | VPC range |
| `LatestAmiId` | AL2023 arm64 SSM parameter | AMI of the EC2 instance. The public parameter re-resolves on every stack update, so a new AL2023 release replaces the instance and the update fails on the data volume attachment. After the first deploy, pin it: `aws ssm put-parameter --name /cid-test/ec2-ami-id --type String --data-type aws:ec2:image --value <current ImageId>` and pass `ParameterKey=LatestAmiId,ParameterValue=/cid-test/ec2-ami-id` |
| (stack tags) | `stack_tags` from the harness config | `deploy-workload.sh` passes them as `--tags`. Changing them updates every taggable resource, and RDS refuses to modify a stopped DB instance, Aurora cluster or DocumentDB cluster, so the update rolls back (and the rollback can fail too, leaving `UPDATE_ROLLBACK_FAILED`). Start the RDS instance and the Aurora and DocumentDB clusters before a deploy that changes tags, stop them afterwards |
| `InfraDivision` / `InfraApplication` / `InfraEnv` | `platform` / `cid-data-collection-test` / `test` | Cost allocation tags on the non-Bedrock resources |
| `InstanceSchedulerTag` | `cid-test-weekly` | Value of the `Schedule` tag on EC2 and RDS, so AWS Instance Scheduler could take over later |

### Bedrock and Kiro

| Parameter | Default | Description |
|---|---|---|
| `BedrockModelIdSmall` | `us.amazon.nova-micro-v1:0` | System inference profile the small-model application profiles copy |
| `BedrockModelIdLarge` | `us.amazon.nova-lite-v1:0` | System inference profile the larger-model application profiles copy |
| `BedrockFoundationModelArns` | `arn:aws:bedrock:*::foundation-model/amazon.nova-*` | Models the tagged roles may invoke |
| `BedrockSessionUsers` | 8 names | Values of the `user` session tag |
| `KiroSyntheticUsers` | 10 `@example.com` addresses | Users in the synthetic Kiro reports |
| `KiroBackfillDays` | `60` | Days of Kiro reports written at stack creation |
| `KiroCollectorRoleArn` | empty | Collector role to grant read in the Kiro bucket policy. Not needed when the collector is in the same account |

## Outputs

| Output | Use |
|---|---|
| `KiroSourceBucketName` | `KiroSourceBuckets` in the data collection stack |
| `BedrockLogBucketName` | `BedrockSourceBuckets` in the data collection stack |
| `BedrockInvocationLoggingApplied` | `false` means invocation logging was already set elsewhere and was left alone |
| `BedrockGeneratorFunctionName` | Run the generator now: `aws lambda invoke --function-name <name> --cli-binary-format raw-in-base64-out --payload '{"calls": 50}' out.json` |
| `ManagerFunctionName` | Run the window now: payload `{"phase":"up","primary":true}`, later `{"phase":"down"}` |
| `BackupVaultName` | The backup vault |

The test harness can run the manager around a test with `pre_test_lambda` / `post_test_lambda` in
`test-harness.config.yaml` (see `test-harness-example.config.yaml`).

## How cost is kept down

- **Only what you turn on.** `Preset=custom` with only the modules being tested. The VPC is created only
  if a module needs it.
- **Smallest sizes.** t4g.nano, db.t4g.micro single-AZ, Aurora Serverless v2 at 0.5 ACU minimum, DocumentDB serverless at 0.5 DCU, a single
  Fargate task of 0.25 vCPU, cache.t4g.micro, t3.small.search with 10 GiB, a 1 GiB volume. All sizes are parameters.
- **A 3-hour weekly window.** Data collection needs resources to exist when it runs, and billing needs
  them to run for a while, not all week. EC2, RDS, Aurora, DocumentDB and ECS run Monday 06:00 to 09:00 UTC and
  are stopped (or scaled to 0) the rest of the week.
- **Create and delete what cannot be stopped.** OpenSearch, ElastiCache, EKS and Transit Gateway bill by
  the hour and cannot be paused, so the manager creates them at the start of the window and deletes them
  at the end.
- **No NAT gateway, no internet gateway.** Private subnets only; the security group allows no inbound traffic.
  The one always-on network cost is the two ECR interface endpoints (about 15 USD a month) when ECS is on.
- **Short retention.** Backup recovery points are deleted after 7 days. The manager keeps one EBS
  snapshot, one AMI and the last two RDS snapshots. RDS and Aurora automated backups are kept for 1 day.
- **Bounded Bedrock usage.** Nova Micro and Nova Lite, mostly short prompts (some schedules pad a share of
  prompts to a few thousand tokens for size variety), output capped at 64 to 1,024 tokens, a fixed number
  of calls per schedule, and `BedrockCallScale` to turn it down. Kiro data is synthetic and costs only
  the Lambda and a few S3 objects.
- **Paid extras off by default.** `KeepEc2Running`, `CreateSupportCase` and `EnableResilienceHub` are
  `false` unless you set them or use `Preset=all`.
- **Clean delete.** Deleting the stack removes the window-only resources, snapshots, AMI, recovery points
  and bucket contents created by the stack, so nothing is left billing afterwards.

The template description estimates "a few dollars per month" persistent cost plus "roughly one dollar"
per weekly window. That estimate has not been checked against current pricing. Price your module
selection with the AWS Pricing Calculator before leaving the stack running. Resilience Hub bills per
application per month, and a stopped RDS, Aurora or DocumentDB instance still bills for storage.

What still costs money outside the window: EBS volume, snapshots and AMI; RDS, Aurora and DocumentDB storage and
their snapshots; the Bedrock generator calls (every day, not only in the window); S3 storage for the two
source buckets; Resilience Hub if on; EC2 if `KeepEc2Running=true`.
