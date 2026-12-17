'''Rebaseline for test/pr-test.sh (rebaseline: yes|ask and baseline: <branch> in test-harness.config.yaml).

    python3 test/baseline.py teardown   # remove the test stacks, data and tables, without asking
    python3 test/baseline.py deploy     # deploy the templates of the current checkout; exit 1 unless all complete

Run from the repo root of the baseline worktree, after upload.sh, with `bucket` set (run-test-from-scratch.sh
--deploy-only does both). Uses the accounts, prefix and management accounts of the active profile.
'''
import logging
import os
import sys

import boto3

import test_harness_config as cfg
from utils import cleanup_stacks, initial_deploy_stacks

logger = logging.getLogger(__name__)
def teardown():
    '''Remove the stacks of any earlier run so the baseline starts clean.'''
    cleanup_stacks(cloudformation=boto3.client('cloudformation'), account_id=boto3.client('sts').get_caller_identity()['Account'],
                   s3=boto3.resource('s3'), s3client=boto3.client('s3'), athena=boto3.client('athena'),
                   glue=boto3.client('glue'), ask=False)
    return 0


def deploy():
    '''Deploy all test stacks from this checkout; 1 unless every one completed (initial_deploy_stacks checks).'''
    cloudformation = boto3.client('cloudformation')
    account_id = boto3.client('sts').get_caller_identity()['Account']
    org_unit_id = None if cfg.MANAGEMENT else boto3.client('organizations').list_roots()['Roots'][0]['Id']
    try:
        initial_deploy_stacks(cloudformation=cloudformation, account_id=account_id, org_unit_id=org_unit_id, bucket=os.environ['bucket'])
    except RuntimeError as exc:
        logger.error(f'baseline: {exc}')
        return 1
    return 0


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    commands = {'teardown': teardown, 'deploy': deploy}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    sys.exit(commands[sys.argv[1]]())
