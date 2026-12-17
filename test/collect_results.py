"""Write a short Markdown summary of a from-scratch test run.

    python3 test/collect_results.py <results_dir> [--since <ISO time>]

Reads <results_dir>/junit.xml (written by pytest through PYTEST_ADDOPTS) and the CloudFormation events of
the CID stacks in the data collection account and every management account from test-harness.config.yaml,
including nested stacks, and writes <results_dir>/summary.md. Read-only: it makes no changes in AWS.
"""
import sys
import argparse
import datetime
import xml.etree.ElementTree as ET  # nosec B405 - parses the junit file this run wrote, not external input
from pathlib import Path

import test_harness_config as cfg

STACKS = ['OptimizationDataReadPermissionsStack', 'OptimizationDataCollectionStack', 'SupportCaseSummarizationStack']
NOISE = ('Resource creation cancelled', 'Resource update cancelled', 'Resource deletion cancelled')


def read_junit(path):
    """[(test, outcome, first line of the message)] from a pytest junit file; [] when it is missing."""
    if not path.exists():
        return []
    rows = []
    for case in ET.parse(path).getroot().iter('testcase'):  # nosec B314 - see import
        outcome, message = 'passed', ''
        for tag in ('failure', 'error', 'skipped'):
            node = case.find(tag)
            if node is not None:
                outcome = {'failure': 'failed'}.get(tag, tag)
                message = (node.get('message') or node.text or '').strip().splitlines()[0][:200] if (node.get('message') or node.text) else ''
                break
        rows.append((case.get('name'), outcome, message))
    return rows


def stack_failures(cloudformation, stack_name, since, depth=0):
    """[(stack, resource, reason)] for FAILED events of a stack and its nested stacks, newer than `since`."""
    try:
        events = cloudformation.get_paginator('describe_stack_events').paginate(StackName=stack_name).build_full_result()['StackEvents']
    except cloudformation.exceptions.ClientError:
        return []  # stack does not exist
    found, nested = [], set()
    for event in events:
        if since and event['Timestamp'] < since:
            continue
        if event['ResourceType'] == 'AWS::CloudFormation::Stack' and event['LogicalResourceId'] != event['StackName'] and event.get('PhysicalResourceId'):
            nested.add(event['PhysicalResourceId'])
        reason = event.get('ResourceStatusReason') or ''
        if event['ResourceStatus'].endswith('FAILED') and not reason.startswith(NOISE):
            found.append((event['StackName'], event['LogicalResourceId'], reason.replace('\n', ' ')[:400]))
    if depth < 3:
        for child in sorted(nested):
            found += stack_failures(cloudformation, child, since, depth + 1)
    return found


def collect(since):
    """[(account, stack, resource, reason)] across the data collection and management accounts."""
    targets = [(cfg.DATA_COLLECTION, [cfg.PREFIX + s for s in STACKS] + ([cfg.SETTINGS['workload_stack']] if cfg.SETTINGS['workload_stack'] else []))]
    targets += [(m, [cfg.PREFIX + 'OptimizationDataReadPermissionsStack']) for m in cfg.MANAGEMENT]
    rows = []
    for entry, names in targets:
        cloudformation = cfg.session_for(entry).client('cloudformation')
        account = entry.get('account_id') or cfg.session_for(entry).client('sts').get_caller_identity()['Account']
        for name in names:
            rows += [(account, *row) for row in stack_failures(cloudformation, name, since)]
    return rows


def write_summary(results_dir, tests, failures):
    """Write summary.md and return the overall result: PASS or FAIL."""
    failed = [t for t in tests if t[1] in ('failed', 'error')]
    result = 'FAIL' if failed or failures or not tests else 'PASS'
    lines = [f'# From-scratch test: {result}', '',
             f'- Profile: {cfg.SETTINGS["profile"] or "none (no config file)"}, prefix `{cfg.PREFIX}`',
             f'- Tests: {sum(t[1] == "passed" for t in tests)} passed, {len(failed)} failed, '
             f'{sum(t[1] == "skipped" for t in tests)} skipped' + ('' if tests else ' (no junit.xml: the run stopped before pytest finished)'),
             f'- CloudFormation failures: {len(failures)}']
    info = results_dir / 'run-info.txt'
    baseline = [line.split(': ', 1)[1] for line in (info.read_text(encoding='utf-8').splitlines() if info.exists() else [])
                if line.startswith('baseline: ')]
    if baseline:  # pr-test.sh with a baseline profile: "<ref> (<commit>)", then "deployed" or "FAILED"
        lines.append(f'- Baseline: {", ".join(baseline)}' + (' (see `baseline.log`; the PR test did not run)' if 'FAILED' in baseline else
                                                             ' (the PR run updated these stacks)'))
    lines.append('')
    if failed:
        lines += ['## Failed tests', '', '| Test | Message |', '|---|---|']
        lines += [f'| `{name}` | {msg.replace("|", "/")} |' for name, _, msg in failed] + ['']
    if failures:
        lines += ['## CloudFormation failures', '', '| Account | Stack | Resource | Reason |', '|---|---|---|---|']
        lines += [f'| {a} | {s} | {r} | {why.replace("|", "/")} |' for a, s, r, why in failures] + ['']
    lines += ['Full output: `run.log`. Lambda and Step Function errors of the modules: `test/diagnose.sh`.', '']
    (results_dir / 'summary.md').write_text('\n'.join(lines), encoding='utf-8')
    return result


def main():
    """Entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('results_dir', type=Path)
    parser.add_argument('--since', help='ignore CloudFormation events before this ISO time (UTC)')
    args = parser.parse_args()
    since = datetime.datetime.fromisoformat(args.since.replace('Z', '+00:00')) if args.since else None
    result = write_summary(args.results_dir, read_junit(args.results_dir / 'junit.xml'), collect(since))
    print(f'{result}: {args.results_dir / "summary.md"}')
    return 0 if result == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
