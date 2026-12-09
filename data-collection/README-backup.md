# AWS Backup module

## Overview
Collects AWS Backup **backup jobs**, **copy jobs** and **restore jobs** of the whole AWS Organization from each management (payer)
account, using AWS Backup [cross-account monitoring](https://docs.aws.amazon.com/aws-backup/latest/devguide/manage-cross-account.html#enable-cross-account)
(`ByAccountId='*'`). Default schedule: the main `Schedule` of the data collection stack.

## How it works
- One Step Function per object (`BackupJobs`, `CopyJobs`, `RestoreJobs`) calls the module Lambda once per management account.
- The Lambda assumes the management account role and calls `ListBackupJobs` / `ListCopyJobs` / `ListRestoreJobs` in **every region of
  `RegionsInScope`**. In the `aws` partition `us-east-1` is always included, because earlier versions collected only `us-east-1`.
- Each run collects jobs completed from the last collection day **of that region** (at most 30 days back) until today, so a region that was
  skipped or deferred is caught up by the next run.
- The Lambda checks its remaining time before every API page. When the time budget is reached, the remaining regions are returned as
  `regions_deferred` and collected by the next run.

## Deployment
- Data collection stack: `IncludeBackupModule=yes`; the regions come from the stack parameter `RegionsInScope`.
- Management account stack: the read role already allows `backup:List*Jobs` / `backup:Describe*Job`.
- Cross-account monitoring must be enabled in AWS Backup settings of the management account.

S3 layout: `backup/backup-<object>-data/payer_id=<payer>/year=YYYY/month=MM/day=DD/<region>-YYYY-MM-DD.json`
(files written by earlier versions are named `YYYY-MM-DD.json` and hold `us-east-1` jobs).

## Tables
`backup_backup_jobs_data`, `backup_copy_jobs_data`, `backup_restore_jobs_data`: one row per job, the API response flattened with `_`
(for example `createdby_backupplanid`). Columns follow the AWS Backup API (`ListBackupJobs`, `ListCopyJobs`, `ListRestoreJobs`).

The crawlers use the schema-safe configuration (`MergeNewColumns`, `DeleteBehavior: LOG`): an optional field that is missing from a new
crawl (for example `statusmessage` when no restore job failed) is not removed from the table.

## Data stored
`statusmessage` (backup, copy and restore jobs) holds the AWS Backup status text of the job, as returned by the API.

## Errors and skipped regions
| Situation | Result |
|---|---|
| AWS Backup not available in a region | skipped, listed in `regions_unsupported` |
| Region not enabled (`UnrecognizedClientException`, `InvalidClientTokenId`, ...) | skipped, listed in `regions_unsupported` |
| Cross-account monitoring not enabled | the account fails with a message pointing to the setting |
| Other API error in a region | logged and listed in `errors`; the account fails only when no region was collected |
| S3 / KMS upload error | the account fails (data would be lost) |

## Known constraints
- Jobs are collected per management account; delegated administrator accounts are not used yet.
- A job collected again on a later day (overlap of one day per run) appears twice; views should keep one row per job id.
