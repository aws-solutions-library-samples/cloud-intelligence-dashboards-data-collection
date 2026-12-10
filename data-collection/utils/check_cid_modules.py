#!/usr/bin/env python3
"""Check that Metadata.CidModules in deploy-data-collection.yaml matches the template.

CidModules is the module catalog read by `cid-cmd dc-*`. This check fails when:
  - an Include<X>Module parameter has no CidModules entry (or several do)
  - an entry names a parameter, companion or required module that doesn't exist
  - a module has no nested stack guarded by an Equals condition on its Include parameter

Usage: python3 data-collection/utils/check_cid_modules.py [path/to/deploy-data-collection.yaml]
"""
import sys
from pathlib import Path

import yaml

DEFAULT_TEMPLATE = Path(__file__).resolve().parent.parent / 'deploy' / 'deploy-data-collection.yaml'
ALLOWED_KEYS = {'include', 'requires', 'companions', 'support-plan'}
SUPPORT_PLANS = {'business'}


class CfnLoader(yaml.SafeLoader):  # pylint: disable=too-many-ancestors
    """SafeLoader that turns CFN short-form tags (!Ref, !If, ...) into {'Tag': value}."""


def _cfn_tag(loader, tag_suffix, node):
    if isinstance(node, yaml.ScalarNode):
        value = loader.construct_scalar(node)
    elif isinstance(node, yaml.SequenceNode):
        value = loader.construct_sequence(node, deep=True)
    else:
        value = loader.construct_mapping(node, deep=True)
    return {tag_suffix: value}


CfnLoader.add_multi_constructor('!', _cfn_tag)


def include_param_of_condition(condition):
    """Return the Include param for a condition like !Equals [!Ref IncludeXModule, 'yes'], else None."""
    equals = condition.get('Equals') if isinstance(condition, dict) else None
    if isinstance(equals, list) and len(equals) == 2 and isinstance(equals[0], dict):
        ref = equals[0].get('Ref')
        if isinstance(ref, str) and ref.startswith('Include') and equals[1] == 'yes':
            return ref
    return None


def check_entry(module_id, entry, ctx):
    """Return errors for one CidModules entry; records its include param in ctx['seen'].

    ctx: {'modules', 'params', 'include_params', 'seen'}
    """
    modules, params, include_params, seen = ctx['modules'], ctx['params'], ctx['include_params'], ctx['seen']
    if not isinstance(entry, dict):
        return [f'{module_id}: entry must be a mapping']
    errors = [f'{module_id}: unknown key {key!r} (allowed: {sorted(ALLOWED_KEYS)})' for key in set(entry) - ALLOWED_KEYS]
    include = entry.get('include')
    if include not in include_params:
        errors.append(f'{module_id}: include {include!r} is not an Include<X>Module parameter')
    elif include in seen:
        errors.append(f'{module_id}: include {include} is already used by {seen[include]}')
    else:
        seen[include] = module_id
    errors += [f'{module_id}: requires unknown module {req!r}' for req in entry.get('requires', []) if req not in modules]
    errors += [f'{module_id}: companion {comp!r} is not a parameter' for comp in entry.get('companions', []) if comp not in params]
    plan = entry.get('support-plan')
    if plan is not None and plan not in SUPPORT_PLANS:
        errors.append(f'{module_id}: support-plan {plan!r} not in {sorted(SUPPORT_PLANS)}')
    return errors


def stacked_include_params(template):
    """Return the Include params that guard at least one nested stack via an Equals condition."""
    include_of_condition = {name: include_param_of_condition(cond) for name, cond in template.get('Conditions', {}).items()}
    return {
        include_of_condition.get(res.get('Condition'))
        for res in template.get('Resources', {}).values()
        if res.get('Type') == 'AWS::CloudFormation::Stack'
    }


def check(template_path):
    """Return a list of error strings (empty = OK)."""
    template = yaml.load(Path(template_path).read_text(encoding='utf-8'), Loader=CfnLoader)  # nosec B506
    params = template.get('Parameters', {})
    modules = template.get('Metadata', {}).get('CidModules')
    if not isinstance(modules, dict) or not modules:
        return ['Metadata.CidModules is missing or empty']

    include_params = {name for name in params if name.startswith('Include') and name.endswith('Module')}
    seen = {}
    ctx = {'modules': modules, 'params': params, 'include_params': include_params, 'seen': seen}
    errors = []
    for module_id, entry in modules.items():
        errors += check_entry(module_id, entry, ctx)
    errors += [f'{include}: no Metadata.CidModules entry' for include in sorted(include_params - set(seen))]
    stacked = stacked_include_params(template)
    errors += [f'{module_id}: no nested stack with a condition equal to {include}=yes'
               for include, module_id in sorted(seen.items()) if include not in stacked]
    return errors


def main():
    """CLI entry point."""
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_TEMPLATE
    errors = check(path)
    for error in errors:
        print(f'ERROR {error}')
    if errors:
        return 1
    print(f'OK {path}: Metadata.CidModules matches the template')
    return 0


if __name__ == '__main__':
    sys.exit(main())
