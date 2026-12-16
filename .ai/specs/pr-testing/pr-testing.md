# Pull Request Testing

How to deploy and test a branch or pull request in test accounts, by a person or an AI assistant, and
how to read a failure. For reviewing the code itself, see [pr-review.md](../pr-review/pr-review.md).

---

## 1. Pieces

| Piece | What it does |
|---|---|
| `test/test-harness.config.yaml` | Your accounts: AWS profiles, region, prefixes, management accounts, teardown, workload stack. Gitignored; start from `test/test-harness-example.config.yaml`. Without it, the current credentials' account is used for everything |
| `test/workload-stacks/deploy-workload.sh` | Creates or updates the test workload stack, so the modules have resources to collect. Deploy once per account and keep it |
| `test/pr-test.sh <branch \| pr/<n>>` | Checks the ref out into a temporary worktree, runs the from-scratch test there, writes `test/results/<ref>-<time>/` |
| `test/run-test-from-scratch.sh` | The test itself: uploads templates, deploys the stacks, triggers collection, checks the Athena tables |
| `test/collect_results.py` | Writes `summary.md`: test results and CloudFormation failures, including nested stacks. Read-only |
| `test/diagnose.sh` | Module Lambda and Step Function errors of the last run |

The Data Exports stacks (`data-exports/deploy/data-exports-aggregation.yaml`) are not part of the run.
Deploy them once if the change needs CUR 2.0, FOCUS, Cost Optimization Hub or Carbon data.

## 2. Before a run

- **Use test accounts only.** The run deploys and deletes stacks, empties the data bucket and deletes the
  `optimization_data` Glue database. Never point the config at an account that holds data someone uses.
- **Don't run untrusted code with credentials.** A pull request from a fork runs its own templates and
  Lambda code in your accounts. Review it first (pr-review), then test.
- **Credentials:** every profile in the config must work; `test_harness_config.py` checks each account id
  before anything changes and stops on a mismatch.
- **Region:** set `region` in the config. It sets both `AWS_REGION` and `AWS_DEFAULT_REGION`; the AWS CLI
  reads `AWS_REGION` first, so a stray value in the shell otherwise sends some calls elsewhere.
- **Teardown:** `teardown_before: yes` removes stacks of an earlier run. `teardown_after: ask` prompts,
  which needs a terminal; use `yes` or `no` for unattended runs. `--no-teardown` keeps the stacks.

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
