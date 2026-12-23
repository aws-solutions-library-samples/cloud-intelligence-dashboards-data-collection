"""Run the pre_test_lambda or post_test_lambda of the active profile (test-harness.config.yaml).

    python3 test/hooks.py pre|post

Each Lambda is invoked synchronously and waited for (Lambda's limit is 15 minutes), never retried. Exit 1 when a
step cannot be invoked or the function raises. A function that only starts something long running returns before
that is ready.
"""
import base64
import json
import sys
import time

import boto3
from botocore.config import Config

import test_harness_config as cfg

# Wait longer than Lambda can run, and never retry: a retry would invoke the function a second time.
CLIENT_CONFIG = Config(read_timeout=910, connect_timeout=30, retries={'total_max_attempts': 1}, tcp_keepalive=True)


def run(when):
    """Run the steps for when='pre' or 'post' in order; False at the first failure."""
    for step in cfg.PRE_TEST_LAMBDA if when == 'pre' else cfg.POST_TEST_LAMBDA:
        name, payload = step['function'], step.get('payload') or {}
        if step.get('delay_seconds'):
            print(f'{when}-test: waiting {step["delay_seconds"]}s before {name}', flush=True)
            time.sleep(step['delay_seconds'])
        print(f'{when}-test: invoking {name} {json.dumps(payload)} and waiting for it to finish', flush=True)
        start = time.time()
        try:
            session = boto3.session.Session(profile_name=step.get('aws_profile') or cfg.DATA_COLLECTION.get('aws_profile'),
                                            region_name=step.get('region') or cfg.SETTINGS['region'])
            response = session.client('lambda', config=CLIENT_CONFIG).invoke(
                FunctionName=name, InvocationType='RequestResponse', LogType='Tail', Payload=json.dumps(payload))
            result = response['Payload'].read().decode('utf-8')
        except Exception as exc:  # pylint: disable=broad-exception-caught
            print(f'{when}-test: FAILED to run {name}: {type(exc).__name__}: {exc}', flush=True)
            return False
        if response.get('FunctionError') or response['StatusCode'] != 200:
            print(f'{when}-test: FAILED, {name} returned an error: {result}', flush=True)
            print(base64.b64decode(response.get('LogResult', '')).decode('utf-8', 'replace'), flush=True)
            return False
        print(f'{when}-test: {name} finished in {time.time() - start:.0f}s: {result}', flush=True)
    return True


if __name__ == '__main__':
    if len(sys.argv) != 2 or sys.argv[1] not in ('pre', 'post'):
        sys.exit(__doc__)
    sys.exit(0 if run(sys.argv[1]) else 1)
