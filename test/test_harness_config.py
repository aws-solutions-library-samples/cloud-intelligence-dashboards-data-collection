"""Optional settings for the from-scratch test: test-harness.config.yaml next to this file.

Without the file nothing changes: the current credentials' account is both the data collection
and the management account, and the names below are used.

With the file, the profile named by `active_profile` sets the prefixes, regions, the data
collection account and the management (payer) account(s). Every module is always tested.

    active_profile: main-dev
    defaults:                       # optional, applies to every profile
      prefix: CID-DC-
      bucket_prefix: cid-data-
      regions_in_scope: us-east-1,eu-west-1
      region: us-east-1             # optional, otherwise the AWS CLI profile's region
      teardown_before: no           # ask | yes | no: remove stacks left from an earlier run before deploying
      teardown_after: ask           # ask | yes | no: remove the stacks after the tests (ask = y/N prompt, as before)
                                    # any case; also y/n, true/false, on/off, 1/0; ask also a, prompt
      workload_stack: cid-workloads-for-testing   # optional: test workload stack (test/workload-stacks) to check or deploy
      workload_preset: all          # Preset parameter used when deploy-workload.sh creates that stack
      baseline: main                # optional: name of the baseline branch, tag or commit (used by rebaseline)
      pre_test_lambda:              # optional: Lambda(s) run before the test, e.g. to start test resources
        function: cid-test-manager  # name or ARN; invoked synchronously (see hooks.py)
        payload: {phase: up}        # optional event
      post_test_lambda:             # optional: run after the test, also when it fails or is interrupted
        function: cid-test-manager
        payload: {phase: down}
      rebaseline: no                # ask | yes | no, pr-test.sh only: remove the stacks, deploy baseline fresh,
                                    # then test the PR as an update over it (the PR run then skips teardown_before)
    profiles:
      main-dev:
        data_collection: {aws_profile: cid-dev-finops, account_id: '111111111111'}
        management:                 # optional, otherwise the data collection account
          - {aws_profile: cid-dev-mgmt, account_id: '222222222222'}

Each account_id is checked against its aws_profile before anything is deployed.
Run as a script, this prints shell variables for run-test-from-scratch.sh and diagnose.sh
(nothing when there is no config file).
"""
import os
import sys
import shlex
from pathlib import Path

CONFIG_FILE = Path(__file__).resolve().parent / 'test-harness.config.yaml'

# Values used when there is no config file, or when the config does not set them.
DEFAULTS = {
    'prefix': 'CID-DC-',
    'bucket_prefix': 'cid-data-',
    'regions_in_scope': 'us-east-1,eu-west-1',
    'region': None,
    'teardown_before': 'no',   # no: deploy over whatever exists, as before
    'teardown_after': 'ask',   # ask: the y/N prompt after the tests, as before
    'workload_stack': None,    # None: no test workload stack is checked or deployed
    'workload_preset': 'all',
    'baseline': None,          # name of the baseline branch, tag or commit; used only when rebaseline is on
    'rebaseline': 'no',        # no: test the PR over whatever is deployed, as before
    'stack_tags': None,        # extra tags on every stack the harness deploys: list of {key: value} or one mapping
    'pre_test_lambda': None,   # None: nothing is invoked before the test
    'post_test_lambda': None,  # None: nothing is invoked after the test
}
HOOK_KEYS = ('pre_test_lambda', 'post_test_lambda')
HOOK_STEP_KEYS = {'function', 'payload', 'aws_profile', 'region', 'delay_seconds'}
# Accepted spellings, compared case-insensitively. YAML may also hand over a bool (yes/no/true/false/on/off) or 0/1.
TEARDOWN_ALIASES = {
    'no': {'n', 'no', 'false', 'f', 'off', '0'},
    'yes': {'y', 'yes', 'true', 't', 'on', '1'},
    'ask': {'a', 'ask', 'prompt'},
}


def _teardown_choice(key, raw):
    """Resolve a teardown_* value to 'yes', 'no' or 'ask'."""
    text = ('yes' if raw else 'no') if isinstance(raw, bool) else str(raw).strip().lower()
    for choice, spellings in TEARDOWN_ALIASES.items():
        if text in spellings:
            return choice
    accepted = '; '.join(f'{c}: {", ".join(sorted(s))}' for c, s in TEARDOWN_ALIASES.items())
    raise SystemExit(f'{CONFIG_FILE.name}: {key} {raw!r} is not recognised. Use {accepted} (any case)')
PROFILE_KEYS = set(DEFAULTS) | {'description', 'data_collection', 'management'}


def _hook(key, raw):
    """Resolve pre_test_lambda / post_test_lambda to a list of steps. Accepts one mapping or a list of them,
    each with function (required), payload, aws_profile, region and delay_seconds (wait before this step)."""
    if raw in (None, '', []):
        return []
    steps = raw if isinstance(raw, list) else [raw]
    for step in steps:
        if not isinstance(step, dict) or not step.get('function') or set(step) - HOOK_STEP_KEYS:
            raise SystemExit(f'{CONFIG_FILE.name}: {key} needs function, and accepts only {sorted(HOOK_STEP_KEYS)}: {step!r}')
        delay = step.get('delay_seconds', 0)
        if not isinstance(delay, int) or delay < 0:
            raise SystemExit(f'{CONFIG_FILE.name}: {key} delay_seconds must be a whole number of seconds, not {delay!r}')
    return [dict(step) for step in steps]


def _stack_tags(raw):
    """Resolve stack_tags to CloudFormation [{'Key': k, 'Value': v}]. Accepts a mapping ({a: '1', b: '2'}) or a
    list of one-entry mappings (- a: '1'). Values must be strings or numbers: an unquoted yes/no is a YAML bool
    and is refused rather than guessed."""
    if raw in (None, '', []):
        return []
    items = raw if isinstance(raw, list) else [raw]
    tags = {}
    for item in items:
        if not isinstance(item, dict):
            raise SystemExit(f'{CONFIG_FILE.name}: stack_tags entries must be mappings like "- auto-delete: \'no\'", not {item!r}')
        for key, value in item.items():
            if isinstance(value, bool) or not isinstance(value, (str, int, float)):
                raise SystemExit(f'{CONFIG_FILE.name}: stack_tags {key!r} value {value!r} must be a quoted string, e.g. {key}: "no"')
            key, value = str(key), str(value)
            if not 1 <= len(key) <= 128 or len(value) > 256 or key.lower().startswith('aws:'):
                raise SystemExit(f'{CONFIG_FILE.name}: stack_tags {key!r}: keys are 1-128 characters and cannot start with aws:, values at most 256')
            tags[key] = value
    if len(tags) > 49:  # CloudFormation allows 50 stack tags; the harness adds its own branch tag
        raise SystemExit(f'{CONFIG_FILE.name}: stack_tags has {len(tags)} tags, at most 49 are allowed')
    return [{'Key': k, 'Value': v} for k, v in tags.items()]


def _load():
    """Return the settings of the active profile, or the defaults when there is no config file."""
    settings = dict(DEFAULTS, profile=None, data_collection={}, management=[])
    if not CONFIG_FILE.exists():
        return settings
    import yaml  # only needed with a config file  # pylint: disable=import-outside-toplevel
    cfg = yaml.safe_load(CONFIG_FILE.read_text(encoding='utf-8')) or {}
    profiles = cfg.get('profiles') or {}
    name = cfg.get('active_profile')
    if name not in profiles:
        raise SystemExit(f'{CONFIG_FILE.name}: active_profile {name!r} is not in profiles ({", ".join(profiles) or "none"})')
    profile = profiles[name] or {}
    for where, block, allowed in (('defaults', cfg.get('defaults') or {}, set(DEFAULTS)), (f'profile {name}', profile, PROFILE_KEYS)):
        unknown = set(block) - allowed
        if unknown:
            hint = ' (python: is a top-level key, next to active_profile)' if 'python' in unknown else ''
            raise SystemExit(f'{CONFIG_FILE.name}: unknown key(s) {sorted(unknown)} in {where}{hint}. Allowed: {sorted(allowed)}')
    settings.update(cfg.get('defaults') or {})
    settings.update({k: v for k, v in profile.items() if k in DEFAULTS})
    settings['profile'] = name
    settings['data_collection'] = dict(profile.get('data_collection') or {})
    management = profile.get('management') or []
    settings['management'] = [dict(m) for m in ([management] if isinstance(management, dict) else management)]
    for m in settings['management']:
        if not m.get('aws_profile'):
            raise SystemExit(f'{CONFIG_FILE.name}: every management entry needs an aws_profile ({m})')
    for key in ('teardown_before', 'teardown_after', 'rebaseline'):
        settings[key] = _teardown_choice(key, settings[key])
    settings['stack_tags'] = _stack_tags(settings['stack_tags'])
    for key in HOOK_KEYS:
        settings[key] = _hook(key, settings[key])
    if settings['baseline'] is not None:
        settings['baseline'] = str(settings['baseline']).strip() or None
    if settings['rebaseline'] != 'no' and not settings['baseline']:
        raise SystemExit(f'{CONFIG_FILE.name}: rebaseline is {settings["rebaseline"]} in profile {name} but no baseline '
                         '(branch name) is set. Add e.g. baseline: main to the profile or to defaults')
    return settings


def write_run_config(path, rebaselined):
    """Write the copy of the config pr-test.sh gives the PR run: baseline, rebaseline and the test Lambdas removed
    everywhere (older branches reject unknown keys, and pr-test.sh runs the Lambdas itself) and, after a rebaseline, teardown_before: no in the active profile,
    so the PR run updates the baseline stacks instead of removing them. The copy loses comments."""
    import yaml  # pylint: disable=import-outside-toplevel
    cfg = yaml.safe_load(CONFIG_FILE.read_text(encoding='utf-8')) or {}
    for block in [cfg.get('defaults') or {}] + list((cfg.get('profiles') or {}).values()):
        if isinstance(block, dict):
            block.pop('baseline', None)
            block.pop('rebaseline', None)
            for key in HOOK_KEYS:
                block.pop(key, None)
    if rebaselined:
        cfg['profiles'][cfg['active_profile']]['teardown_before'] = 'no'
    Path(path).write_text(yaml.safe_dump(cfg, sort_keys=False), encoding='utf-8')


SETTINGS = _load()
PREFIX = SETTINGS['prefix']
BUCKET_PREFIX = SETTINGS['bucket_prefix']
REGIONS = SETTINGS['regions_in_scope']
DATA_COLLECTION = SETTINGS['data_collection']
MANAGEMENT = SETTINGS['management']  # empty: the data collection account is the management account
TEARDOWN_BEFORE = SETTINGS['teardown_before']  # 'yes' | 'no' | 'ask', already resolved
TEARDOWN_AFTER = SETTINGS['teardown_after']    # the --no-teardown option still skips it
BASELINE = SETTINGS['baseline']
REBASELINE = SETTINGS['rebaseline']  # 'yes' | 'no' | 'ask', already resolved
STACK_TAGS = SETTINGS['stack_tags'] if CONFIG_FILE.exists() else []  # [{'Key', 'Value'}], already validated
PRE_TEST_LAMBDA = SETTINGS['pre_test_lambda'] or []    # list of steps, see _hook
POST_TEST_LAMBDA = SETTINGS['post_test_lambda'] or []


def teardown(when):
    """(run, ask) for when='before' or 'after'. run=False: skip; ask=True: y/N prompt before deleting."""
    if when not in ('before', 'after'):
        raise ValueError(f"teardown(): when must be 'before' or 'after', not {when!r}")
    choice = TEARDOWN_BEFORE if when == 'before' else TEARDOWN_AFTER
    return choice != 'no', choice == 'ask'

# The tests use the default boto3 session everywhere; point it at the data collection account.
if DATA_COLLECTION.get('aws_profile'):
    os.environ['AWS_PROFILE'] = DATA_COLLECTION['aws_profile']
if SETTINGS['region']:
    # The AWS CLI reads AWS_REGION before AWS_DEFAULT_REGION, so set both: a stray AWS_REGION in the shell
    # would otherwise send CLI calls to another region than the boto3 calls.
    os.environ['AWS_DEFAULT_REGION'] = SETTINGS['region']
    os.environ['AWS_REGION'] = SETTINGS['region']


def session_for(entry):
    """boto3 session for a data_collection or management entry."""
    import boto3  # only needed with a config file  # pylint: disable=import-outside-toplevel
    return boto3.session.Session(profile_name=entry.get('aws_profile'), region_name=SETTINGS['region'])


def management_account_ids(default):
    """Comma list for ManagementAccountID; `default` (the data collection account) without management entries."""
    return ','.join(str(m['account_id']) for m in MANAGEMENT) if MANAGEMENT else default


def _check_identities():
    """Fail before any change if a profile signs in to a different account than the config says."""
    for role, entry in [('data collection', DATA_COLLECTION)] + [('management', m) for m in MANAGEMENT]:
        try:
            got = session_for(entry).client('sts').get_caller_identity()['Account']
        except Exception as exc:  # pylint: disable=broad-exception-caught
            raise SystemExit(f'{CONFIG_FILE.name}: cannot sign in to the {role} account with AWS profile '
                             f'{entry.get("aws_profile")!r}: {type(exc).__name__}. Refresh credentials and retry.') from None
        want = entry.get('account_id')
        if want and str(want) != got:
            raise SystemExit(f'{CONFIG_FILE.name}: {role} profile {entry.get("aws_profile")!r} is account {got}, '
                             f'config says {want}. Refusing to continue.')
        entry['account_id'] = got


if CONFIG_FILE.exists():
    _check_identities()
    print(f'{CONFIG_FILE.name}: profile {SETTINGS["profile"]}, data collection {DATA_COLLECTION["account_id"]}, '
          f'management {management_account_ids(DATA_COLLECTION["account_id"])}, prefix {PREFIX}, '
          f'teardown before {TEARDOWN_BEFORE} / after {TEARDOWN_AFTER}'
          + (f', rebaseline {REBASELINE} from {BASELINE}' if REBASELINE != 'no' else ''), file=sys.stderr)


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == '--write-run-config' and sys.argv[3] in ('rebaselined', 'plain'):
        write_run_config(sys.argv[2], rebaselined=sys.argv[3] == 'rebaselined')
        sys.exit(0)
    if CONFIG_FILE.exists():
        q = shlex.quote
        lines = [f'HARNESS_PROFILE={q(SETTINGS["profile"])}', f'PREFIX={q(PREFIX)}', f'BUCKET_PREFIX={q(BUCKET_PREFIX)}',
                 f'MGMT_PROFILES={q(" ".join(m["aws_profile"] for m in MANAGEMENT))}']
        if DATA_COLLECTION.get('aws_profile'):
            lines.append(f'export AWS_PROFILE={q(DATA_COLLECTION["aws_profile"])}')
        if SETTINGS['region']:
            lines.append(f'export AWS_DEFAULT_REGION={q(SETTINGS["region"])}')
            lines.append(f'export AWS_REGION={q(SETTINGS["region"])}')
        if SETTINGS['workload_stack']:
            lines.append(f'WORKLOAD_STACK={q(SETTINGS["workload_stack"])}')
            lines.append(f'WORKLOAD_PRESET={q(SETTINGS["workload_preset"])}')
        if STACK_TAGS:
            # For the AWS CLI: --tags $STACK_TAGS (unquoted: one Key=...,Value=... word per tag)
            cli_tags = ' '.join(f"Key={t['Key']},Value={t['Value']}" for t in STACK_TAGS)
            lines.append(f'STACK_TAGS={q(cli_tags)}')
        if PRE_TEST_LAMBDA:
            lines.append('PRE_TEST_LAMBDA=yes')
        if POST_TEST_LAMBDA:
            lines.append('POST_TEST_LAMBDA=yes')
        if REBASELINE != 'no':
            lines.append(f'BASELINE={q(BASELINE)}')
            lines.append(f'REBASELINE={q(REBASELINE)}')
        print('\n'.join(lines))
