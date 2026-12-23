# Pull Request Testing

How to deploy and test a branch or pull request in test accounts, by a person or an AI assistant, and
how to read a failure. For reviewing the code itself, see [pr-review.md](../pr-review/pr-review.md).

---

## 1. Pieces

| Piece | What it does |
|---|---|
| `test/test-harness.config.yaml` | Your accounts: AWS profiles, region, prefixes, management accounts, teardown, workload stack. Gitignored; start from `test/test-harness-example.config.yaml`. Without it, the current credentials' account is used for everything |
| `test/workload-stacks/deploy-workload.sh` | Creates or updates the test workload stack, so the modules have resources to collect. Deploy once per account and keep it |
| `test/pr-test.sh <branch \| pr/<n>>` | Checks the ref out into a temporary worktree, runs the from-scratch test there, writes `test/results/<profile>-<time>/` (active profile, UTC time; the ref is in `run-info.txt`) |
| `--harness=auto\|own\|this` | Which `test/` runs. `auto` (default): the ref's own when it has `test/test_harness_config.py`, otherwise this checkout's copied over it (refs from before the config-file harness was merged; `test_from_scratch.py` stays the ref's). Use `own` for module PRs, which add their module to `test/utils.py`: `this` replaces that file and warns |
| `test/run-test-from-scratch.sh` | The test itself: uploads templates, deploys the stacks, triggers collection, checks the Athena tables |
| `test/baseline.py` | `teardown` / `deploy` for a `rebaseline` run, called by `pr-test.sh` (`run-test-from-scratch.sh --deploy-only` for the deploy) |
| `test/collect_results.py` | Writes `summary.md`: test results and CloudFormation failures, including nested stacks. Read-only |
| `test/diagnose.sh` | Module Lambda and Step Function errors of the last run |

The Data Exports stacks (`data-exports/deploy/data-exports-aggregation.yaml`) are not part of the run.
Deploy them once if the change needs CUR 2.0, FOCUS, Cost Optimization Hub or Carbon data.

## 2. Before a run

- **Use test accounts only.** The run deploys and deletes stacks, empties the data bucket and deletes the
  `optimization_data` Glue database. Never point the config at an account that holds data someone uses.
- **Don't run untrusted code with credentials.** A pull request from a fork runs its own templates and
  Lambda code in your accounts. Review it first (pr-review), then test.
- **Python:** the scripts use one interpreter, chosen by `test/python-env.sh`: `PYTHON` from the
  environment, else top-level `python:` in `test/test-harness.config.yaml`, else `<repo>/.venv/bin/python`.
  They stop if it is missing or older than 3.12. Create the venv once from the repo root:
  `python3.14 -m venv .venv && .venv/bin/pip install -r test/requirements.txt`. The helper also puts wrappers
  first on `PATH`, so the repo's own scripts that call `python3` and `pip3` (the layer builds) get the same
  interpreter; `pr-test.sh` exports `PYTHON` so the run in its temporary clone uses it too.
- **Stack tags:** `stack_tags` (in `defaults` or a profile, a list of `- key: "value"` or one mapping) is added
  to every stack the harness deploys and to the test workload stack; CloudFormation propagates stack tags to
  the resources. Quote the values: an unquoted `no` is a YAML boolean and the loader refuses it.
- **Credentials:** every profile in the config must work; `test_harness_config.py` checks each account id
  before anything changes and stops on a mismatch.
- **Region:** set `region` in the config. It sets both `AWS_REGION` and `AWS_DEFAULT_REGION`; the AWS CLI
  reads `AWS_REGION` first, so a stray value in the shell otherwise sends some calls elsewhere.
- **Teardown:** `teardown_before: yes` removes stacks of an earlier run. `teardown_after: ask` prompts,
  which needs a terminal; use `yes` or `no` for unattended runs. `--no-teardown` keeps the stacks.
- **Upgrade test (`rebaseline`):** `baseline` names the branch, tag or commit with the current production
  code (for example `main`); `rebaseline: yes` (or `ask`, which prompts) makes `pr-test.sh` remove the test
  stacks, deploy `baseline` fresh in a second worktree, and run the PR test only if every baseline stack
  completes. The PR run then updates those stacks (it ignores `teardown_before`). `origin/<baseline>` is
  fetched when it exists. `rebaseline` without `baseline` stops the run when the config loads. The
  baseline is deployed with the harness of your checkout, because older branches can't read the config;
  parameters the baseline templates don't declare are dropped and listed in `baseline.log`. The PR run
  still empties the data bucket before collecting, so it checks that the stack update succeeds and that
  collection works afterwards, not that old partitions survive (for that, follow coding-standards §6.7).

## 3. Run

```bash
cp test/test-harness-example.config.yaml test/test-harness.config.yaml   # once; edit accounts
test/workload-stacks/deploy-workload.sh                                  # once per account
test/pr-test.sh my-feature-branch                                        # or pr/512
```

A run takes about an hour. Run it in the background and read `run.log` for progress. `--keep-worktree`
keeps the checkout for debugging.

## 4. Read the result

Start with `summary.md`, then:

| Symptom | Look at |
|---|---|
| Rebaseline failed (`Baseline: ... FAILED` in the summary) | `baseline.log`. The PR test did not run; the failure is in the baseline ref or its parameters, not in the PR |
| `Deploy failed, not running collection or tests` (every test errors) | The message names each stack that is not COMPLETE in each account and its first failure reason. A failed create is deleted, so the stack is "missing". Example: `You must enable organizations access to operate a service managed stack set` = run `aws cloudformation activate-organizations-access` in that management account |
| A stack failed | The CloudFormation failures table. The first failure is the cause; later ones are usually "cancelled" or rollbacks (filtered out) |
| `Validation failed` with no resource | `aws cloudformation describe-events --stack-name <stack>`: the `VALIDATION_ERROR` event names the resource, for example a bucket name that already exists |
| An Athena table is empty | `test/diagnose.sh`, then `s3://<bucket>/logs/modules/` for the module's error log (implementation.md, Failure handling) |
| No `junit.xml` | The run stopped before pytest: deploy or upload failed; see the end of `run.log` |
| Region or account looks wrong | The first line of `run.log` shows the profile, accounts and prefix used |

Report the failure with: the first failing resource and its reason, the likely cause in the changed code
(file and line), and whether it is caused by the change or by the test environment (leftover resources,
quotas, missing workload). Re-run only after fixing the cause.

## 5. Safety rules for an assistant running this

- Ask before every command that creates, updates or deletes resources, unless the user asked for that
  run. Listing and describing need no confirmation.
- Use only the accounts and profiles in `test/test-harness.config.yaml`. Don't touch stacks or resources
  the harness did not create; leave unrelated stacks alone even if they look abandoned.
- Before deleting anything that blocks a run (for example a leftover bucket), show what it holds and ask.
- Don't commit `test/test-harness.config.yaml`, `test/results/` or any account id.
