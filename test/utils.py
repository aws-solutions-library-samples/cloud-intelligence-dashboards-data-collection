import os
import io
import gzip
import json
import time
import logging
import subprocess #nosec B404
from datetime import datetime, timedelta, timezone

import boto3

import test_harness_config as cfg  # optional test-harness.config.yaml; without it nothing changes


logger = logging.getLogger(__name__)
version = json.load(open('data-collection/utils/version.json'))['version']

HEADER = '\033[95m'
BLUE = '\033[94m'
CYAN = '\033[96m'
GREEN = '\033[92m'
WARNING = '\033[93m'
RED = '\033[91m'
END = '\033[0m'
BOLD = '\033[1m'
UNDERLINE = '\033[4m'

region = boto3.session.Session().region_name
account_id = boto3.client('sts').get_caller_identity()['Account']

PREFIX = cfg.PREFIX                 # default "CID-DC-"
BUCKET_PREFIX = cfg.BUCKET_PREFIX   # default 'cid-data-'
REGIONS = cfg.REGIONS               # default "us-east-1,eu-west-1"
# Kiro source bucket holding the test user-activity CSVs. Defaults to the
# per-account naming convention; override with KIRO_SOURCE_BUCKETS to point at
# a specific bucket without committing an account id to source control.
KIRO_SOURCE_BUCKETS = os.environ.get('KIRO_SOURCE_BUCKETS', f'cid-dc-kiro-activity-{account_id}')
# Bedrock source locations used by the integration test. Each comma-separated
# value is bucket-name for root delivery or bucket-name/prefix for prefixed
# delivery. Override without committing an account ID to source control.
BEDROCK_SOURCE_BUCKETS = os.environ.get('BEDROCK_SOURCE_BUCKETS', f'bedrock-logs-{account_id}-{region}')
TMP_BUCKET_PREFIX =  f'cid-{account_id}-test'
TMP_BUCKET = f'{TMP_BUCKET_PREFIX}-{region}'

def clean_bucket(s3, s3client, account_id, full=True):
    try:
        bucket_name = f"{BUCKET_PREFIX}{account_id}"

        if full:
            # Delete all
            logger.info(f'Emptying the bucket {CYAN}{bucket_name}{END}')
            s3.Bucket(bucket_name).object_versions.delete()
        else:
            # Delete all objects older than 5 mins
            now = datetime.utcnow().replace(tzinfo=timezone(timedelta()))
            objects = s3client.list_objects_v2(Bucket=bucket_name).get('Contents', [])
            if objects:
                logger.info(f'Removing old objects the bucket {CYAN}{bucket_name}{END}')
            for obj in objects:
                age_mins =  (now-obj['LastModified']).total_seconds() / 60
                if age_mins > 5:
                    logger.info(f"{age_mins} mins old. deleting {obj['Key']}")
                    s3client.delete_object(Bucket=bucket_name, Key=obj['Key'])
    except Exception as exc:
        if 'NoSuchBucket' not in str(exc):
            logger.exception(exc)

    for region in REGIONS.split(','):
        try:
            bucket_name = f"{BUCKET_PREFIX}{account_id}.{region}"
            s3.Bucket(bucket_name).object_versions.delete()
        except:
            pass


def athena_query(athena, sql_query, sleep_duration=1, database: str=None, catalog: str='AwsDataCatalog', workgroup: str='primary'):
    """ Executes an AWS Athena Query and return dict"""
    context = {}
    if database: context['Database'] = database
    if catalog: context['Catalog'] = catalog
    
    # Set up S3 output location for Athena query results
    result_configuration = {
        'OutputLocation': f's3://{BUCKET_PREFIX}{account_id}/athena-results/'
    }
    
    response = athena.start_query_execution(
        QueryString=sql_query,
        QueryExecutionContext=context,
        ResultConfiguration=result_configuration,
        WorkGroup=workgroup,
    )
    query_id = response.get('QueryExecutionId')
    current_status = athena.get_query_execution(QueryExecutionId=query_id)['QueryExecution']['Status']
    while current_status['State'] in ['SUBMITTED', 'RUNNING', 'QUEUED']:
        current_status = athena.get_query_execution(QueryExecutionId=query_id)['QueryExecution']['Status']
        time.sleep(sleep_duration)
    if current_status['State'] != "SUCCEEDED":
        failure_reason = current_status['StateChangeReason']
        logger.debug(f'Full query: {repr(sql_query)}')
        raise Exception('Athena query failed: {}'.format(failure_reason))
    results = athena.get_query_results(QueryExecutionId=query_id)
    if not results['ResultSet']['Rows']:
        return []
    keys = [r['VarCharValue'] for r in results['ResultSet']['Rows'][0]['Data']]
    return [ dict(zip(keys, [r.get('VarCharValue') for r in row['Data']])) for row in results['ResultSet']['Rows'][1:]]


def watch_stacks(cloudformation, stack_names = None):
    ''' watch stacks while they are IN_PROGRESS and/or until they are deleted'''
    if stack_names is None:
        stack_names = []

    last_update = {stack_name: None for stack_name in stack_names}
    while True:
        in_progress = False
        for stack_name in stack_names[:]:
            try:
                events = cloudformation.describe_stack_events(StackName=stack_name)['StackEvents']
            except cloudformation.exceptions.ClientError as exc:
                if 'does not exist' in exc.response['Error']['Message']:
                    stack_names.remove(stack_name)
            else:
                # Check events
                for e in events:
                    if not last_update.get(stack_name) or last_update.get(stack_name) < e['Timestamp']:
                        line = '\t'.join( list( dict.fromkeys([
                            e['Timestamp'].strftime("%H:%M:%S"),
                            stack_name,
                            e['LogicalResourceId'],
                            e['ResourceStatus'],
                            e.get('ResourceStatusReason',''),
                        ])))
                        if '_COMPLETE' in line: color = GREEN
                        elif '_IN_PROGRESS' in line: color = ''
                        elif '_FAILED' in line or 'failed to create' in line: color = RED
                        else: color = ''
                        logger.info(f'{color}{line}{END}')
                        last_update[stack_name] = e['Timestamp']
            try:
                current_stack = cloudformation.describe_stacks(StackName=stack_name)['Stacks'][0]
                if 'IN_PROGRESS' in current_stack['StackStatus']:
                    in_progress = True
            except:
                pass

            try:
                # Check nested stacks
                for res in cloudformation.s3clients(StackName=stack_name)['StackResourceSummaries']:
                    if res['ResourceType'] == 'AWS::CloudFormation::Stack':
                        name = res['PhysicalResourceId'].split('/')[-2]
                        if name not in stack_names:
                            stack_names.append(name)
            except:
                pass

        if not stack_names or not in_progress: break
        time.sleep(5)


def _bucket_policy(s3c, bucket):
    '''The bucket policy as a dict; an empty policy only when the bucket has none (other errors are raised).'''
    try:
        return json.loads(s3c.get_bucket_policy(Bucket=bucket)['Policy'])
    except s3c.exceptions.ClientError as exc:
        if exc.response['Error']['Code'] != 'NoSuchBucketPolicy':
            raise
        return {'Version': '2012-10-17', 'Statement': []}


def revoke_template_read(bucket):
    '''Remove the statement grant_template_read added; delete the policy if nothing else is left.'''
    s3c = boto3.client('s3')
    policy = _bucket_policy(s3c, bucket)
    kept = [s for s in policy['Statement'] if s.get('Sid') != 'CidTestManagementTemplateRead']
    if len(kept) == len(policy['Statement']):
        return
    logger.info(f'removing the management template read grant from {bucket}')
    if kept:
        s3c.put_bucket_policy(Bucket=bucket, Policy=json.dumps(dict(policy, Statement=kept)))
    else:
        s3c.delete_bucket_policy(Bucket=bucket)


def grant_template_read(bucket, account_ids):
    '''Let the management accounts read the uploaded templates (cfn/*). Only used with management accounts in the config.'''
    s3c = boto3.client('s3')
    policy = _bucket_policy(s3c, bucket)
    policy['Statement'] = [s for s in policy['Statement'] if s.get('Sid') != 'CidTestManagementTemplateRead']
    policy['Statement'].append({
        'Sid': 'CidTestManagementTemplateRead',
        'Effect': 'Allow',
        'Principal': {'AWS': [f'arn:aws:iam::{a}:root' for a in sorted(set(account_ids))]},
        'Action': 's3:GetObject',
        'Resource': f'arn:aws:s3:::{bucket}/cfn/*',
    })
    logger.info(f'granting s3:GetObject on {bucket}/cfn/* to {sorted(set(account_ids))}')
    s3c.put_bucket_policy(Bucket=bucket, Policy=json.dumps(policy))


def declared_parameters(cloudformation, url, parameters):
    '''Drop parameters the template does not declare (CloudFormation rejects them). This lets one harness
    deploy another branch's templates, e.g. a baseline from main where module parameters were renamed.'''
    try:
        declared = {p['ParameterKey'] for p in cloudformation.get_template_summary(TemplateURL=url)['Parameters']}
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning(f'cannot read the parameters of {url}, passing all of them: {exc}')
        return parameters
    dropped = [p['ParameterKey'] for p in parameters if p['ParameterKey'] not in declared]
    if dropped:
        logger.warning(f'{url.rsplit("/", 1)[-1]} does not declare {", ".join(dropped)}: not passed')
    return [p for p in parameters if p['ParameterKey'] in declared]


def deploy_stack(cloudformation, stack_name: str, url: str, parameters: list[dict]):

    parameters = declared_parameters(cloudformation, url, parameters)
    options = dict(
        StackName=stack_name,
        Capabilities=['CAPABILITY_IAM', 'CAPABILITY_NAMED_IAM', 'CAPABILITY_AUTO_EXPAND'],
        # stack_tags from test-harness.config.yaml; CloudFormation propagates stack tags to the resources.
        Tags=[{'Key': 'branch', 'Value': 'branch'}] + [t for t in cfg.STACK_TAGS if t['Key'] != 'branch'],
        NotificationARNs=[],
        TemplateURL=url,
        Parameters=parameters,
    )

    try:
        res = cloudformation.create_stack(
            EnableTerminationProtection=False,
            OnFailure='DELETE',
            TimeoutInMinutes=60,
            **options,
        )
        logger.info(f'{stack_name} started creation started {res}')
    except cloudformation.exceptions.AlreadyExistsException:
        try:
            logger.info(f'{stack_name} exists')
            cloudformation.update_stack(
                **options,
            )
        except cloudformation.exceptions.ClientError as exc:
            if 'No updates are to be performed.' in str(exc):
                logger.info(f'No updates are to be performed for {stack_name}')
            else:
                logger.error(exc)
    except Exception as exc:
        logger.error(exc)
        raise

def initial_deploy_stacks(cloudformation, account_id, org_unit_id, bucket):
    logger.info(f"account_id={account_id} region={boto3.session.Session().region_name}")

    # Read permissions go in each management account. Without management accounts in the config: this account, as before.
    read_targets = [(cloudformation, org_unit_id)]
    if cfg.MANAGEMENT:
        sessions = [cfg.session_for(m) for m in cfg.MANAGEMENT]
        read_targets = [(s.client('cloudformation'), s.client('organizations').list_roots()['Roots'][0]['Id']) for s in sessions]
        grant_template_read(bucket, [m['account_id'] for m in cfg.MANAGEMENT])
    for read_cloudformation, read_org_unit_id in read_targets:
        deploy_stack(
            cloudformation=read_cloudformation,
            stack_name=f'{PREFIX}OptimizationDataReadPermissionsStack',
            url=f'https://{bucket}.s3.amazonaws.com/cfn/data-collection/v{version}/deploy-data-read-permissions.yaml',
            parameters=[
                {'ParameterKey': 'CFNSourceBucket',                 'ParameterValue': bucket},
                {'ParameterKey': 'DataCollectionAccountID',         'ParameterValue': account_id},
                {'ParameterKey': 'ManagementAccountRole',           'ParameterValue': "Lambda-Assume-Role-Management-Account"},
                {'ParameterKey': 'MultiAccountRoleName',            'ParameterValue': "Optimization-Data-Multi-Account-Role"},
                {'ParameterKey': 'AllowModuleReadInMgmt',           'ParameterValue': "yes"},
                {'ParameterKey': 'OrganizationalUnitIds',           'ParameterValue': read_org_unit_id},
                {'ParameterKey': 'ResourcePrefix',                  'ParameterValue': PREFIX},
                {'ParameterKey': 'IncludeBudgetsModule',            'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeComputeOptimizerModule',   'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeCostAnomalyModule',        'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeSupportCasesModule',       'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeECSChargebackModule',      'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeInventoryCollectorModule', 'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeRDSUtilizationModule',     'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeRDSModule',                'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeRightsizingModule',        'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeTAModule',                 'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeTransitGatewayModule',     'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeBackupModule',             'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeHealthEventsModule',       'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeLicenseManagerModule',     'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeServiceQuotasModule',      'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeResilienceHubModule',      'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeMarketplaceModule',        'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeIdentityCenterModule',     'ParameterValue': "yes"},
                {'ParameterKey': 'IncludeOpsAgentModule',           'ParameterValue': "yes"},
           ]
        )

    deploy_stack(
        cloudformation=cloudformation,
        stack_name=f'{PREFIX}OptimizationDataCollectionStack',
        url=f'https://{bucket}.s3.amazonaws.com/cfn/data-collection/v{version}/deploy-data-collection.yaml',
        parameters=[
            {'ParameterKey': 'CFNSourceBucket',                 'ParameterValue': bucket},
            {'ParameterKey': 'RegionsInScope',                  'ParameterValue': REGIONS},
            {'ParameterKey': 'DestinationBucket',               'ParameterValue': BUCKET_PREFIX},
            {'ParameterKey': 'Schedule',                        'ParameterValue': 'rate(1 day)'},
            {'ParameterKey': 'ScheduleFrequent',                'ParameterValue': 'rate(1 day)'},
            {'ParameterKey': 'ManagementAccountID',             'ParameterValue': cfg.management_account_ids(account_id)},
            {'ParameterKey': 'ManagementAccountRole',           'ParameterValue': "Lambda-Assume-Role-Management-Account"},
            {'ParameterKey': 'MultiAccountRoleName',            'ParameterValue': "Optimization-Data-Multi-Account-Role"},
            {'ParameterKey': 'ResourcePrefix',                  'ParameterValue': PREFIX},
            {'ParameterKey': 'IncludeTransitGatewayModule',     'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeBudgetsModule',            'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeComputeOptimizerModule',   'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeECSChargebackModule',      'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeInventoryCollectorModule', 'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeOrgDataModule',            'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeRDSUtilizationModule',     'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeCostAnomalyModule',        'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeSupportCasesModule',       'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeTAModule',                 'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeBackupModule',             'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeAWSFeedsModule',           'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeISVFeedsModule',           'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeHealthEventsModule',       'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeLicenseManagerModule',     'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeQuickSightModule',         'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeServiceQuotasModule',      'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeEUCUtilizationModule',     'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeResilienceHubModule',      'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeMarketplaceModule',        'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeKiroUserActivityModule',   'ParameterValue': "yes"},
            {'ParameterKey': 'KiroSourceBuckets',               'ParameterValue': KIRO_SOURCE_BUCKETS},
            {'ParameterKey': 'IncludeBedrockModule',            'ParameterValue': "yes"},
            {'ParameterKey': 'BedrockSourceBuckets',            'ParameterValue': BEDROCK_SOURCE_BUCKETS},
            {'ParameterKey': 'IncludeReferenceModule',          'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeIdentityCenterModule',     'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeRDSModule',          'ParameterValue': "yes"},
            {'ParameterKey': 'IncludeOpsAgentModule',        'ParameterValue': "yes"},
        ]
    )

    # Wait for data collection stacks first (summarization depends on exports from data collection)
    logger.info('Waiting for data collection stacks')
    if cfg.MANAGEMENT:
        for read_cloudformation, _ in read_targets:
            watch_stacks(read_cloudformation, [f'{PREFIX}OptimizationDataReadPermissionsStack'])
        watch_stacks(cloudformation, [f'{PREFIX}OptimizationDataCollectionStack'])
    else:
        watch_stacks(cloudformation, [
            f'{PREFIX}OptimizationDataReadPermissionsStack',
            f'{PREFIX}OptimizationDataCollectionStack',
        ])

    # Deploy summarization after data collection exports are available
    deploy_stack(
        cloudformation=cloudformation,
        stack_name=f'{PREFIX}SupportCaseSummarizationStack',
        url=upload_to_s3('case-summarization/deploy/case-summarization.yaml'),
        parameters=[
           # FIXME: use a lambda layer from the current version of the code
           # {'ParameterKey': 'LambdaLayerBucketPrefix',                  'ParameterValue': f"cid-{account_id}-layer"},
        ]
    )

    logger.info('Waiting for summarization stack')
    watch_stacks(cloudformation, [
        f'{PREFIX}SupportCaseSummarizationStack'
    ])

    problems = stack_problems(cloudformation, account_id, read_targets)
    if problems:  # stop here: collection and every table test would fail without these stacks
        raise RuntimeError('Deploy failed, not running collection or tests: ' + '; '.join(problems))
    logger.info('All stacks deployed')


def _failure_reason(cloudformation, stack_name):
    '''First FAILED reason of the latest stack with this name, including one deleted after a failed create.'''
    try:
        summaries = [s for s in cloudformation.get_paginator('list_stacks').paginate().search('StackSummaries')
                     if s['StackName'] == stack_name]
        stack_id = max(summaries, key=lambda s: s['CreationTime'])['StackId']
        events = cloudformation.describe_stack_events(StackName=stack_id)['StackEvents']
        failed = [e for e in reversed(events) if 'FAILED' in e['ResourceStatus'] and e.get('ResourceStatusReason')
                  and 'cancelled' not in e['ResourceStatusReason']]
        return f"{failed[0]['LogicalResourceId']}: {failed[0]['ResourceStatusReason']}" if failed else 'no failure reason found'
    except Exception as exc:  # pylint: disable=broad-exception-caught
        return f'reason unknown ({exc})'


def stack_problems(cloudformation, account_id, read_targets=None):
    '''Stacks of this run that are not CREATE_COMPLETE or UPDATE_COMPLETE, as "<account> <stack>: <status> (<reason>)".
    A failed create is deleted (OnFailure=DELETE), so a missing stack counts as failed.'''
    read_stack = f'{PREFIX}OptimizationDataReadPermissionsStack'
    checks = [(cloudformation, account_id, f'{PREFIX}OptimizationDataCollectionStack'),
              (cloudformation, account_id, f'{PREFIX}SupportCaseSummarizationStack')]
    if cfg.MANAGEMENT:
        checks += [(cfg.session_for(m).client('cloudformation'), m['account_id'], read_stack) for m in cfg.MANAGEMENT]
    else:
        checks.append((cloudformation, account_id, read_stack))
    problems = []
    for client, account, stack_name in checks:
        try:
            status = client.describe_stacks(StackName=stack_name)['Stacks'][0]['StackStatus']
        except client.exceptions.ClientError:
            status = 'missing'
        logger.info(f'{account} {stack_name}: {status}')
        if status not in ('CREATE_COMPLETE', 'UPDATE_COMPLETE'):
            problems.append(f'{account} {stack_name}: {status} ({_failure_reason(client, stack_name)})')
    return problems


def launch_(state_machine_arns, lambda_arns=None, lambda_norun_arns=None, wait=True):
    stepfunctions = boto3.client('stepfunctions')
    logs_client = boto3.client('logs')
    started = datetime.now().astimezone()

    # Execute lambdas
    lambda_arns = lambda_arns or []
    for lambda_arn in lambda_arns:
        boto3.client('lambda').invoke(
            FunctionName=lambda_arn.split(':')[-1],
            InvocationType='Event', # Async
        )
    lambda_arns = set((lambda_norun_arns or []) + (lambda_arns or []))


    # Execute sate machines
    execution_arns = []

    for state_machine_arn in state_machine_arns:
        try:
            executions = stepfunctions.list_executions(
                stateMachineArn=state_machine_arn,
            )['executions']
            for execution in executions:
                if execution['status'] == 'RUNNING':
                    execution_arns.append(execution['executionArn'])
                if (started - execution['startDate']).total_seconds() < 1 * 60:
                    logger.info(f"Already started {execution['executionArn']}")
                    break # no need to start execution if there is a recent one
            else:
                execution_arn = stepfunctions.start_execution(stateMachineArn=state_machine_arn)['executionArn']
                logger.info(f'Starting {execution_arn}')
                execution_arns.append(execution_arn)

            # Extract Lambda function ARNs from the state machine definition
            state_machine_definition = json.loads(stepfunctions.describe_state_machine(stateMachineArn=state_machine_arn)['definition'])
            def _extract_lambda_arns(state):
                if str(state).startswith('arn:aws:lambda:') or str(state).startswith('arn:aws-cn:lambda:'):
                    lambda_arns.add(state)
                elif isinstance(state, dict):
                    for value in state.values():
                        _extract_lambda_arns(value)
                elif isinstance(state, list):
                    for item in state:
                        _extract_lambda_arns(item)
            _extract_lambda_arns(state_machine_definition)
        except Exception as exc:
            print(exc)

    if not wait:
        return

    # Wait for state machines to complete
    last_log_time = {lambda_arn: int(time.time()) * 1000 for lambda_arn in lambda_arns}
    execution_results = {execution_arn: None for execution_arn in execution_arns}
    running = True
    time.sleep(20) # should refactor to base on waiting on crawlers
    while running:
        # check if there are running stepfunctions
        running = False
        for execution_arn in execution_arns:
            res = stepfunctions.describe_execution(executionArn=execution_arn)
            if res['status'] == 'RUNNING':
                running = True
            else:
                if not execution_results[execution_arn]:
                    execution_results[execution_arn] = res['status']
                    if res['status'].upper() in ['FAILED']:
                        logger.warning(f"{execution_arn} {res['status']}")
                    else:
                        logger.info(f"{execution_arn} {res['status']}")
        # read logs of all lambdas
        for lambda_arn in lambda_arns:
            function_name = lambda_arn.split(':')[-1]
            log_groups = logs_client.describe_log_groups(logGroupNamePrefix='/aws/lambda/' + function_name)
            for log_group in log_groups['logGroups']:
                events = logs_client.filter_log_events(
                    logGroupName=log_group['logGroupName'],
                    startTime=last_log_time[lambda_arn]
                )['events']
                if events:
                    last_log_time[lambda_arn] = events[-1]['timestamp'] + 1
                for event in events:
                    if 'error' in event['message'].lower() or 'exception' in event['message'].lower():
                        logger.warning(
                            datetime.utcfromtimestamp(event['timestamp']/1000).strftime('%Y-%m-%d %H:%M:%S') + ' ' +
                            function_name  + ': ' +
                            event['message'][:-1]
                        )
    # Show results
    for arn, res in execution_results.items():
        if str(res).upper() in ['FAILED']:
            logger.warning(f'{arn} {res}')
        else:
            logger.info(f'{arn} {res}')



def trigger_update(account_id):
    session = boto3.session.Session()
    region = session.region_name
    partition = session.get_partition_for_region(session.region_name)
    state_machine_arns = [
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}budgets-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}ecs-chargeback-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}inventory-OpensearchDomains-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}inventory-ElasticacheClusters-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}inventory-RdsDbInstances-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}inventory-EBS-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}inventory-AMI-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}inventory-Snapshot-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}inventory-Ec2Instances-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}inventory-VpcInstances-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}inventory-RdsDbSnapshots-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}inventory-LambdaFunctions-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}inventory-NetworkInterfaces-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}inventory-WorkSpaces-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}inventory-RdsDbClusters-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}inventory-EKSClusters-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}inventory-DocdbInstances-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}rds-usage-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}transit-gateway-StateMachine',
        f'arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}trusted-advisor-StateMachine',
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}cost-anomaly-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}support-cases-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}organizations-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}compute-optimizer-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}pricing-AmazonRDS-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}pricing-AmazonEC2-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}pricing-AmazonElastiCache-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}pricing-AmazonES-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}pricing-AWSComputeSavingsPlan-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}pricing-AWSLambda-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}pricing-RegionalServices-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}pricing-RegionNames-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}pricing-AmazonWorkSpaces-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}backup-CopyJobs-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}backup-RestoreJobs-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}backup-BackupJobs-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}aws-feeds-Blog-Post-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}aws-feeds-Whats-New-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}isv-feeds-Whats-New-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}aws-feeds-Security-Bulletin-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}aws-feeds-YouTube-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}health-events-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}license-manager-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}quicksight-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}service-quotas-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}workspaces-metrics-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}resilience-hub-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}marketplace-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}reference-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}identity_center-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}rds-maintenance-StateMachine",
        f"arn:{partition}:states:{region}:{account_id}:stateMachine:{PREFIX}rds-clustersnapshot-StateMachine",
    ]
    lambda_arns = []
    lambda_norun_arns = []
    launch_(state_machine_arns, lambda_arns, lambda_norun_arns, wait=True)


def cleanup_stacks(cloudformation, account_id, s3, s3client, athena, glue, ask=True):  # pylint: disable=unused-argument  # athena kept for callers
    ''' delete the stacks, data and tables. ask=False skips the y/N prompt (teardown_before/after: yes in the config) '''
    if ask:
        try:
            choice = input('Run teardown and delete all stacks? (y/N): ')
            if choice.lower() != 'y':
                logger.info('Teardown skipped')
                return
        except EOFError:
            logger.info('Non-interactive mode, skipping teardown')
            return

    try:
        clean_bucket(s3=s3, s3client=s3client, account_id=account_id)
    except Exception as exc:
        logger.warning(f'Exception: {exc}')

    stop_executions()  # a collection still running from an earlier run writes to the bucket after it is emptied
    # Summarization imports the data collection stack's bucket export, so CloudFormation refuses to delete the
    # data collection stack while summarization exists ("Cannot delete export ... in use"): delete it first.
    # The data bucket must be empty when its stack is deleted, so empty it again right before, and once more on a retry.
    groups = ([f'{PREFIX}SupportCaseSummarizationStack'],
              [f'{PREFIX}OptimizationDataReadPermissionsStack', f'{PREFIX}OptimizationDataCollectionStack'],
              [f'{PREFIX}OptimizationDataCollectionStack'])  # retry, only if the delete failed
    for number, group in enumerate(groups):
        if number == 2 and not _exists(cloudformation, group[0]):
            break
        if number:
            clean_bucket(s3=s3, s3client=s3client, account_id=account_id)
        for stack_name in group:
            try:
                cloudformation.delete_stack(StackName=stack_name)
                logger.info(f'deleting {stack_name} initiated' + (' (retry)' if number == 2 else ''))
            except cloudformation.exceptions.ClientError as exc:
                logger.error(f'{stack_name} {exc}')
        watch_stacks(cloudformation, list(group))
    for management in cfg.MANAGEMENT:  # read permissions in the management accounts from the config
        read_cloudformation = cfg.session_for(management).client('cloudformation')
        try:
            read_cloudformation.delete_stack(StackName=f'{PREFIX}OptimizationDataReadPermissionsStack')
            logger.info(f"deleting {PREFIX}OptimizationDataReadPermissionsStack in {management['account_id']} initiated")
        except read_cloudformation.exceptions.ClientError as exc:
            logger.error(f"{management['account_id']} {exc}")
        watch_stacks(read_cloudformation, [f'{PREFIX}OptimizationDataReadPermissionsStack'])
    if cfg.MANAGEMENT and os.environ.get('bucket'):
        try:
            revoke_template_read(os.environ['bucket'])
        except Exception as exc:  # pylint: disable=broad-exception-caught
            logger.warning(f'template read grant not removed from {os.environ["bucket"]}: {exc}')
    left = remaining_stacks(cloudformation)
    if left:  # a surviving stack would be updated, not recreated, so the tables dropped below would never come back
        raise RuntimeError('Teardown incomplete, stacks still exist (tables kept): ' + '; '.join(left))
    # No Athena queries from here on: their results go to the data bucket, and Athena creates that bucket again
    # if it is missing, which then fails the next create of the data collection stack ("already exists").
    # Deleting the Glue database deletes its tables too.
    try:
        glue.delete_database(CatalogId='AwsDataCatalog', Name='optimization_data')
        logger.info('Deleted Glue database optimization_data and its tables')
    except glue.exceptions.EntityNotFoundException:
        pass
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning(f'Glue database optimization_data not deleted: {exc}')
    delete_orphan_data_bucket(s3, s3client, account_id)



def delete_orphan_data_bucket(s3, s3client, account_id):
    '''Delete the data bucket when it outlived its stack (for example recreated by an Athena query): a leftover
    bucket fails the next create of the data collection stack. Called only after that stack is gone.'''
    bucket_name = f'{BUCKET_PREFIX}{account_id}'
    try:
        s3client.head_bucket(Bucket=bucket_name)
    except s3client.exceptions.ClientError:
        return
    logger.info(f'Deleting leftover data bucket {bucket_name}')
    s3.Bucket(bucket_name).object_versions.delete()
    s3client.delete_bucket(Bucket=bucket_name)


def _exists(cloudformation, stack_name):
    '''True while the stack exists (including DELETE_FAILED).'''
    try:
        cloudformation.describe_stacks(StackName=stack_name)
        return True
    except cloudformation.exceptions.ClientError:
        return False


def stop_executions():
    '''Stop running executions of this prefix's state machines in the data collection account.'''
    sfn = boto3.client('stepfunctions')
    for machine in sfn.get_paginator('list_state_machines').paginate().search('stateMachines'):
        if not machine['name'].startswith(PREFIX):
            continue
        for execution in sfn.get_paginator('list_executions').paginate(stateMachineArn=machine['stateMachineArn'],
                                                                       statusFilter='RUNNING').search('executions'):
            try:
                sfn.stop_execution(executionArn=execution['executionArn'], cause='CID test teardown')
                logger.info(f"stopped {machine['name']} execution {execution['name']}")
            except sfn.exceptions.ClientError as exc:
                logger.warning(f"{machine['name']}: {exc}")


def remaining_stacks(cloudformation):
    '''Test stacks that still exist after a teardown, with the reason a delete failed or was canceled.'''
    checks = [(cloudformation, f'{PREFIX}{name}') for name in
              ('SupportCaseSummarizationStack', 'OptimizationDataCollectionStack', 'OptimizationDataReadPermissionsStack')]
    checks += [(cfg.session_for(m).client('cloudformation'), f'{PREFIX}OptimizationDataReadPermissionsStack') for m in cfg.MANAGEMENT]
    left = []
    for client, stack_name in checks:
        try:
            stack = client.describe_stacks(StackName=stack_name)['Stacks'][0]
        except client.exceptions.ClientError:
            continue  # deleted
        left.append(f"{stack_name}: {stack['StackStatus']} ({stack.get('StackStatusReason') or _failure_reason(client, stack_name)})")
    return left

def ensure_source_bucket(bucket_name):
    """Create a module source bucket if it does not exist yet.

    The Kiro and Bedrock modules read from buckets the customer already owns (Kiro
    activity exports, Bedrock invocation logs). The test seeds synthetic data into
    them, so create a private bucket in the test region when it is missing rather
    than failing the whole setup. The test workload stack creates buckets with the
    same names: deploy it before the first test run (see test/workload-stacks).
    """
    s3client = boto3.client('s3', region_name=region)
    try:
        s3client.head_bucket(Bucket=bucket_name, ExpectedBucketOwner=account_id)
        return
    except s3client.exceptions.ClientError as exc:
        if exc.response.get('Error', {}).get('Code') not in ('404', 'NoSuchBucket'):
            raise
    logger.info('Creating source bucket %s in %s', bucket_name, region)
    params = {'Bucket': bucket_name}
    if region != 'us-east-1':
        params['CreateBucketConfiguration'] = {'LocationConstraint': region}
    s3client.create_bucket(**params)
    s3client.put_public_access_block(
        Bucket=bucket_name,
        PublicAccessBlockConfiguration={
            'BlockPublicAcls': True,
            'IgnorePublicAcls': True,
            'BlockPublicPolicy': True,
            'RestrictPublicBuckets': True,
        },
    )


def trigger_kiro_collection(account_id):
    """Seed a Kiro user-activity report at today's partition and run the collector.

    The Kiro collector is a scheduled Lambda (not part of the state-machine
    collection triggered by trigger_update) and it only reads yesterday/today, so
    we seed a synthetic report for today into the source bucket and invoke the
    Lambda synchronously to populate the kiro_user_activity table for the test.
    """
    source_bucket = KIRO_SOURCE_BUCKETS.split(',')[0].strip()
    ensure_source_bucket(source_bucket)
    now = time.gmtime()
    key = (
        f"kiro/AWSLogs/{account_id}/KiroLogs/user_report/{region}/"
        f"{now.tm_year}/{now.tm_mon:02d}/{now.tm_mday:02d}/00/"
        f"KIRO_IDE_{account_id}_user_report_test.csv"
    )
    csv_body = (
        "Date,UserId,Client_Type,Chat_Conversations,Credits_Used,Overage_Cap,"
        "Overage_Credits_Used,Overage_Enabled,ProfileId,Subscription_Tier,Total_Messages\n"
        f"{now.tm_year}-{now.tm_mon:02d}-{now.tm_mday:02d},"
        "test-user-0001,KIRO_IDE,3,39.45,0,0,false,test-profile,PROPLUS,139\n"
    )
    boto3.client('s3').put_object(Bucket=source_bucket, Key=key, Body=csv_body, ContentType='text/csv')
    response = boto3.client('lambda').invoke(
        FunctionName=f'{PREFIX}kiro-user-activity-Lambda',
        InvocationType='RequestResponse',
    )
    payload = json.loads(response['Payload'].read())
    logger.info(f'Kiro collector response: {payload}')


def trigger_bedrock_collection(account_id):
    """Seed 100 realistic Bedrock invocations and run the collector."""
    source_location = BEDROCK_SOURCE_BUCKETS.split(',')[0].strip()
    source_bucket, _, source_prefix = source_location.partition('/')
    source_prefix = source_prefix.rstrip('/')
    ensure_source_bucket(source_bucket)
    now = datetime.now(timezone.utc)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elapsed_seconds = max((now - day_start).total_seconds(), 100)

    workloads = [
        {
            'user': 'user-001', 'role': 'frontend-engineer', 'department': 'engineering',
            'application': 'claude-code', 'use_case': 'coding_assistant',
            'context': 'customer-portal',
            'models': ('anthropic.claude-3-5-sonnet-20241022-v2:0', 'amazon.nova-pro-v1:0'),
        },
        {
            'user': 'user-002', 'role': 'backend-engineer', 'department': 'engineering',
            'application': 'claude-code', 'use_case': 'coding_assistant',
            'context': 'orders-api',
            'models': ('anthropic.claude-3-5-sonnet-20241022-v2:0', 'anthropic.claude-3-haiku-20240307-v1:0'),
        },
        {
            'user': 'user-003', 'role': 'data-engineer', 'department': 'analytics',
            'application': 'developer-assistant', 'use_case': 'coding_assistant',
            'context': 'daily-etl-pipeline',
            'models': ('amazon.nova-pro-v1:0', 'anthropic.claude-3-5-sonnet-20241022-v2:0'),
        },
        {
            'user': 'user-004', 'role': 'security-engineer', 'department': 'security',
            'application': 'code-review-assistant', 'use_case': 'coding_assistant',
            'context': 'identity-service',
            'models': ('anthropic.claude-3-5-sonnet-20241022-v2:0', 'amazon.nova-pro-v1:0'),
        },
        {
            'user': 'user-005', 'role': 'support-agent', 'department': 'customer-support',
            'application': 'retail-chatbot', 'use_case': 'customer_support_chatbot',
            'context': 'online-store',
            'models': ('amazon.nova-lite-v1:0', 'amazon.nova-micro-v1:0'),
        },
        {
            'user': 'user-006', 'role': 'support-agent', 'department': 'customer-support',
            'application': 'travel-chatbot', 'use_case': 'customer_support_chatbot',
            'context': 'travel-booking',
            'models': ('anthropic.claude-3-haiku-20240307-v1:0', 'amazon.nova-lite-v1:0'),
        },
        {
            'user': 'user-007', 'role': 'solutions-architect', 'department': 'field-operations',
            'application': 'enterprise-search', 'use_case': 'enterprise_knowledge',
            'context': 'architecture-knowledge-base',
            'models': ('amazon.nova-pro-v1:0', 'anthropic.claude-3-5-sonnet-20241022-v2:0'),
        },
        {
            'user': 'user-008', 'role': 'financial-analyst', 'department': 'finance',
            'application': 'analytics-copilot', 'use_case': 'data_analysis',
            'context': 'monthly-cloud-spend',
            'models': ('anthropic.claude-3-5-sonnet-20241022-v2:0', 'amazon.nova-pro-v1:0'),
        },
        {
            'user': 'user-009', 'role': 'marketing-manager', 'department': 'marketing',
            'application': 'content-studio', 'use_case': 'content_generation',
            'context': 'product-launch-campaign',
            'models': ('amazon.nova-lite-v1:0', 'anthropic.claude-3-haiku-20240307-v1:0'),
        },
        {
            'user': 'user-010', 'role': 'operations-manager', 'department': 'operations',
            'application': 'document-automation', 'use_case': 'document_processing',
            'context': 'vendor-contracts',
            'models': ('amazon.nova-pro-v1:0', 'anthropic.claude-3-5-sonnet-20241022-v2:0'),
        },
    ]
    prompts = {
        'coding_assistant': [
            'Inspect the failing tests in {context}, identify the root cause, and implement the smallest safe fix.',
            'Review the current changes in {context} for correctness, security issues, and missing edge cases.',
            'Refactor the authentication flow in {context} to remove duplication without changing behavior.',
            'Trace the request path through {context} and explain why the API returns a 500 response.',
            'Add pagination to the list endpoint in {context} while preserving existing client compatibility.',
            'Optimize the slow database query in {context} and explain the expected performance improvement.',
            'Generate unit tests for the retry logic in {context}, including timeout and throttling cases.',
            'Upgrade the deprecated dependency in {context} and update code affected by breaking changes.',
            'Document the local setup and deployment workflow for a new contributor to {context}.',
            'Summarize this pull request for {context} and call out any operational risks before release.',
        ],
        'customer_support_chatbot': [
            'I was charged twice for my last {context} purchase. How can I request a refund?',
            'My {context} order says delivered, but I have not received it. What should I do?',
            'How do I change the email address associated with my {context} account?',
            'Can I cancel my {context} reservation without paying a cancellation fee?',
            'The discount code is not working during {context} checkout. Can you help?',
            'I forgot my password and the {context} reset email has not arrived.',
            'Where can I download an invoice for my recent {context} transaction?',
            'The mobile app crashes whenever I open my {context} booking details.',
            'Can you explain why the total price for {context} changed at checkout?',
            'I need to speak with a person about an urgent issue with {context}.',
        ],
        'enterprise_knowledge': [
            'Find the approved reference architecture for {context} and summarize its required controls.',
            'What is the escalation process documented in {context} for a critical production incident?',
            'Compare the two database migration approaches described in {context}.',
            'Summarize the onboarding checklist in {context} for a new service team.',
            'Which data retention requirements in {context} apply to customer event records?',
            'Locate the runbook in {context} for rotating an expired service certificate.',
            'What availability target and recovery objectives are defined in {context}?',
            'List the owners and review dates for the standards stored in {context}.',
            'Explain the exception process in {context} when a required control cannot be met.',
            'Create a concise FAQ from the most frequently accessed articles in {context}.',
        ],
        'data_analysis': [
            'Analyze {context} and identify the five services with the largest month-over-month increase.',
            'Explain the main drivers behind this week\'s variance in {context}.',
            'Create an executive summary of savings opportunities found in {context}.',
            'Detect unusual daily spikes in {context} and suggest likely causes to investigate.',
            'Group {context} by team and compare actual spend with each team\'s budget.',
            'Forecast the next three months using the seasonality visible in {context}.',
            'Identify resources in {context} with steady spend but very low utilization.',
            'Calculate unit cost per customer transaction from {context}.',
            'Summarize how commitment discounts changed the effective cost in {context}.',
            'Turn the key findings from {context} into three recommendations for leadership.',
        ],
        'content_generation': [
            'Draft a customer announcement for {context} with a clear value proposition and call to action.',
            'Create five concise social posts promoting {context} for technical audiences.',
            'Rewrite the {context} landing-page copy in a direct, helpful tone.',
            'Generate an email subject line and preview text for each stage of {context}.',
            'Turn the product brief for {context} into a 60-second video script.',
            'Create an FAQ that addresses likely customer concerns about {context}.',
            'Suggest ten search-friendly article titles related to {context}.',
            'Adapt the {context} announcement for customers, partners, and internal teams.',
            'Review the draft copy for {context} and remove unsupported claims.',
            'Summarize the results of {context} in a short update for senior leadership.',
        ],
        'document_processing': [
            'Extract renewal dates, notice periods, and payment terms from {context}.',
            'Compare the liability clauses across the latest documents in {context}.',
            'Summarize the obligations assigned to our company in {context}.',
            'Flag missing signatures, exhibits, and required fields in {context}.',
            'Classify each document in {context} by agreement type and business owner.',
            'Identify clauses in {context} that differ from our approved standard language.',
            'Create a table of vendor names, contract values, and expiration dates from {context}.',
            'Find every reference to automatic renewal in {context} and quote the relevant terms.',
            'Draft a plain-language summary of the most recent agreement in {context}.',
            'List the follow-up actions required before the documents in {context} can be approved.',
        ],
    }
    response_text = {
        'coding_assistant': 'I traced the relevant files, identified the failure path, and prepared a focused change with validation steps.',
        'customer_support_chatbot': 'I can help with that request. Here are the relevant account steps and the available support options.',
        'enterprise_knowledge': 'I found the relevant internal guidance and summarized the requirements, owners, and next actions.',
        'data_analysis': 'The analysis shows the primary drivers, notable anomalies, and the highest-impact actions to investigate.',
        'content_generation': 'I created a concise draft tailored to the requested audience, tone, and campaign objective.',
        'document_processing': 'I extracted the requested terms and organized the findings with source references for review.',
    }
    base_tokens = {
        'coding_assistant': (1800, 420),
        'customer_support_chatbot': (180, 120),
        'enterprise_knowledge': (950, 280),
        'data_analysis': (1250, 360),
        'content_generation': (320, 300),
        'document_processing': (1600, 340),
    }

    records = []
    for user_number, workload in enumerate(workloads):
        use_case = workload['use_case']
        for prompt_number, prompt_template in enumerate(prompts[use_case]):
            record_number = user_number * 10 + prompt_number
            prompt = prompt_template.format(context=workload['context'])
            response = response_text[use_case]
            model_id = workload['models'][prompt_number % len(workload['models'])]
            operation = 'Converse' if record_number % 2 == 0 else 'InvokeModel'
            input_base, output_base = base_tokens[use_case]
            input_tokens = input_base + (prompt_number * 97) + (len(prompt.split()) * 2)
            output_tokens = output_base + ((record_number * 37) % 240)
            cache_read_tokens = int(input_tokens * 0.65) if prompt_number > 0 else 0
            cache_write_tokens = int(input_tokens * 0.75) if prompt_number == 0 else 0

            if operation == 'Converse':
                input_body = {'messages': [{'role': 'user', 'content': [{'text': prompt}]}]}
                usage = {
                    'inputTokens': input_tokens,
                    'outputTokens': output_tokens,
                    'totalTokens': input_tokens + output_tokens,
                }
                if use_case in ('coding_assistant', 'document_processing'):
                    usage.update({
                        'cacheReadInputTokens': cache_read_tokens,
                        'cacheWriteInputTokens': cache_write_tokens,
                    })
                output_body = {
                    'output': {'message': {'role': 'assistant', 'content': [{'text': response}]}},
                    'usage': usage,
                    'stopReason': 'end_turn',
                }
            elif model_id.startswith('anthropic.'):
                input_body = {
                    'anthropic_version': 'bedrock-2023-05-31',
                    'max_tokens': 1024,
                    'messages': [{'role': 'user', 'content': prompt}],
                }
                usage = {'input_tokens': input_tokens, 'output_tokens': output_tokens}
                if use_case in ('coding_assistant', 'document_processing'):
                    usage.update({
                        'cache_read_input_tokens': cache_read_tokens,
                        'cache_creation_input_tokens': cache_write_tokens,
                    })
                output_body = {
                    'content': [{'type': 'text', 'text': response}],
                    'usage': usage,
                    'stop_reason': 'end_turn',
                }
            else:
                input_body = {
                    'messages': [{'role': 'user', 'content': [{'text': prompt}]}],
                    'inferenceConfig': {'max_new_tokens': 1024},
                }
                output_body = {
                    'output': {'message': {'role': 'assistant', 'content': [{'text': response}]}},
                    'usage': {
                        'inputTokens': input_tokens,
                        'outputTokens': output_tokens,
                        'totalTokens': input_tokens + output_tokens,
                    },
                    'stopReason': 'end_turn',
                }

            invocation_time = day_start + timedelta(
                seconds=elapsed_seconds * (record_number + 1) / 101
            )
            records.append({
                'schemaType': 'ModelInvocationLog',
                'schemaVersion': '1.0',
                'timestamp': invocation_time.isoformat(),
                'accountId': account_id,
                'region': region,
                'requestId': f'cid-synthetic-{now:%Y%m%d}-{record_number + 1:03d}',
                'operation': operation,
                'modelId': model_id,
                'identity': {
                    'arn': f"arn:aws:sts::{account_id}:assumed-role/{workload['role']}/{workload['user']}"
                },
                'requestMetadata': {
                    'application': workload['application'],
                    'department': workload['department'],
                    'use_case': use_case,
                    'user_role': workload['role'],
                    'synthetic': 'true',
                },
                'input': {
                    'inputBodyJson': input_body,
                    'inputContentType': 'application/json',
                    'inputTokenCount': input_tokens,
                },
                'output': {
                    'outputBodyJson': output_body,
                    'outputContentType': 'application/json',
                    'outputTokenCount': output_tokens,
                },
            })

    assert len(records) == 100
    key_prefix = f'{source_prefix}/' if source_prefix else ''
    key = (
        f'{key_prefix}AWSLogs/{account_id}/BedrockModelInvocationLogs/{region}/'
        f'{now:%Y/%m/%d/%H}/{now:%Y%m%dT%H%M%S000Z}_synthetic-usage.json.gz'
    )
    gz = io.BytesIO()
    with gzip.GzipFile(fileobj=gz, mode='wb') as compressed:
        compressed.write(json.dumps(records).encode('utf-8'))
    boto3.client('s3').put_object(
        Bucket=source_bucket,
        Key=key,
        Body=gz.getvalue(),
        ContentType='application/gzip',
    )
    response = boto3.client('lambda').invoke(
        FunctionName=f'{PREFIX}bedrock-Lambda',
        InvocationType='RequestResponse',
    )
    payload = json.loads(response['Payload'].read())
    logger.info(
        'Seeded %d Bedrock invocations across %d users and %d models. Collector response: %s',
        len(records),
        len(workloads),
        len({record['modelId'] for record in records}),
        payload,
    )


def prepare_stacks(cloudformation, account_id, org_unit_id, s3, s3client, bucket):
    initial_deploy_stacks(cloudformation=cloudformation, account_id=account_id, org_unit_id=org_unit_id, bucket=bucket)
    clean_bucket(s3=s3, s3client=s3client,  account_id=account_id, full=True)
    trigger_update(account_id=account_id)
    trigger_kiro_collection(account_id=account_id)
    trigger_bedrock_collection(account_id=account_id)

def build_layer():
    """delete all content and the bucket"""
    folder = './case-summarization/utils/layer/support-cases-summarization'
    layer_file = subprocess.check_output(folder + '/build-layer.sh').decode().strip() #nosec B603
    upload_to_s3(folder + '/' + layer_file, path=f'cid-llm-lambda-layer/{layer_file}')
    
def upload_to_s3(filename, path=None): # move to tools
    """upload file object to a temporary bucket and return a public url"""
    path = path or os.path.basename(filename)
    s3c = boto3.client('s3')
    bucket = TMP_BUCKET
    try:
        params = {
            "Bucket": bucket,
        }
        if region !='us-east-1':
            params['CreateBucketConfiguration'] = {'LocationConstraint': region}
        s3c.create_bucket(**params)
    except (s3c.exceptions.BucketAlreadyExists, s3c.exceptions.BucketAlreadyOwnedByYou):
        pass
    s3c.upload_file(filename, bucket, path)
    return f'https://{bucket}.s3.amazonaws.com/{path}'

def create_case(support, subject, service_code, severity_code, category_code, communication, cc_email_addresses, language, issue_type):
    """ Creates a support case and returns case information """
    support_case = support.create_case(
        subject=subject,
        serviceCode=service_code,
        severityCode=severity_code,
        categoryCode=category_code,
        communicationBody=communication,
        ccEmailAddresses=cc_email_addresses,
        language=language,
        issueType=issue_type
    )
    return support_case

def trigger_collection(lambda_client, account_id):
    lambda_client.invoke(
        FunctionName='CID-DC-support-cases-Lambda',
        InvocationType='Event',
        Payload=json.dumps(
            {
                "params": "",
                "account": json.dumps(
                    {
                        "account_id": account_id,
                        "account_name": "Test",
                        "payer_id": account_id
                    }
                )
            }
        )
    )

def get_case_data(s3client, account_id, case_id):
    current = datetime.now(timezone.utc)
    bucket_name = f"{BUCKET_PREFIX}{account_id}"

    return json.loads(s3client.get_object(Bucket=bucket_name, Key=f'support-cases/support-cases-data/payer_id={account_id}/account_id={account_id}/year={current.year}/month={current.month}/day={current.day}/{case_id}.json')['Body'].read().decode('utf-8'))
