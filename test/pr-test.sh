#!/bin/bash
# Run the from-scratch test against one branch or pull request, without touching your working copy.
#
#   test/pr-test.sh <branch | pr/<number>> [--keep-worktree] [--harness=auto|own|this] [--no-teardown]
#
#   test/pr-test.sh my-feature-branch
#   test/pr-test.sh pr/512                # fetches refs/pull/512/head from $PR_REMOTE (default: origin)
#
# Steps:
#   1. Check the ref out into a temporary git worktree.
#   2. Pick the harness, then copy test/test-harness.config.yaml in (gitignored, so the worktree has none).
#      --harness=auto (default): the ref's own test/ when it has test/test_harness_config.py; otherwise
#        (refs from before the config-file harness was merged) this checkout's test/ is copied over it.
#      --harness=own: always the ref's own test/. Use it for module PRs: they add their module to test/utils.py.
#      --harness=this: always copy this checkout's test/ over the ref's, except test_from_scratch.py, so the
#        ref's table assertions still run. Templates and Lambda code always come from the ref.
#   3. If the config sets workload_stack, check that the test workload stack exists (see test/workload-stacks).
#   4. If the active profile sets rebaseline (yes, or ask and you answer y): check the baseline ref (e.g. main)
#      out into a second worktree, with this checkout's test/ harness copied over it; remove the existing test
#      stacks; deploy the baseline templates fresh. Stop here if any stack does not complete (baseline.log).
#   5. Run the profile's pre_test_lambda (if set), then test/run-test-from-scratch.sh in the worktree, then the
#      post_test_lambda (also when the run fails or is interrupted). pytest writes junit.xml. After a rebaseline this is an
#      update of the baseline stacks (the run's config copy has teardown_before: no).
#   6. Write test/results/<profile>-<time>/summary.md: test results and CloudFormation failures (read-only).
#      <profile> is the config's active_profile (no-config without the file); the ref is in run-info.txt.
#
# Exit code: 0 when every test passed, no stack failed and the post_test_lambda succeeded, 1 otherwise.
# shellcheck disable=SC2155

set -u
repo=$(git rev-parse --show-toplevel) || exit 1
ref=${1:-}
if [ -z "$ref" ] || [[ "$ref" == -* ]]; then
    sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'
    exit 1
fi
shift
keep=no
harness=auto
pass_args=()
for arg in "$@"; do
    case $arg in
        --keep-worktree) keep=yes ;;
        --harness=*) harness=${arg#--harness=} ;;
        --harness) echo "Use --harness=auto|own|this"; exit 1 ;;
        *) pass_args+=("$arg") ;;
    esac
done

# Load the config first: the results folder is named after the active profile.
HARNESS_PROFILE=no-config
WORKLOAD_STACK=""
BASELINE=""
REBASELINE=""
. "$(dirname "$0")/python-env.sh" || exit 1
harness_cfg=$(cd "$repo/test" && "$PYTHON" test_harness_config.py) || exit 1
eval "$harness_cfg"

stamp=$(date -u +%Y%m%dT%H%M%SZ)
since=$(date -u +%Y-%m-%dT%H:%M:%SZ)
results="$repo/test/results/$HARNESS_PROFILE-$stamp"
worktree=$(mktemp -d "${TMPDIR:-/tmp}/cid-pr-test-XXXXXX")
mkdir -p "$results"

# 1. worktree
if [[ "$ref" == pr/* ]]; then
    number=${ref#pr/}
    git -C "$repo" fetch --quiet "${PR_REMOTE:-origin}" "refs/pull/$number/head" || { echo "Cannot fetch pull request $number"; exit 1; }
    commit=$(git -C "$repo" rev-parse FETCH_HEAD)
else
    commit=$(git -C "$repo" rev-parse --verify --quiet "$ref^{commit}") || { echo "Unknown branch or commit: $ref"; exit 1; }
fi
git -C "$repo" worktree add --quiet --detach "$worktree" "$commit" || exit 1
base_worktree=""
post_due=""
post_failed=""
post_test() {   # once: after the run, or from cleanup when the script stops early
    [ -n "$post_due" ] || return 0
    post_due=""
    "$PYTHON" "$repo/test/hooks.py" post 2>&1 | tee "$results/post-test.log"
    [ "${PIPESTATUS[0]}" -eq 0 ] || { post_failed=yes; echo "ERROR: post-test Lambda failed; test resources may still be running"; }
}
cleanup() {
    post_test
    for wt in "$worktree" $base_worktree; do
        if [ "$keep" = no ]; then
            git -C "$repo" worktree remove --force "$wt"
        else
            echo "Worktree kept: $wt"
        fi
    done
}
trap cleanup EXIT
echo "Testing $ref ($commit) in $worktree"
echo "Results: $results"

# 2. harness and config
case $harness in
    auto) [ -f "$worktree/test/test_harness_config.py" ] && harness=own || harness=this ;;
    own|this) ;;
    *) echo "--harness must be auto, own or this, not $harness"; exit 1 ;;
esac
if [ "$harness" = this ]; then
    (cd "$repo/test" && tar cf - --exclude ./results --exclude ./__pycache__ --exclude ./test_from_scratch.py \
        --exclude ./test-harness.config.yaml .) | (cd "$worktree/test" && tar xf -) || exit 1
    echo "Harness: this checkout's test/ ($(git -C "$repo" rev-parse --short HEAD)$(git -C "$repo" diff --quiet HEAD -- test || echo ', with uncommitted changes')), $ref's test_from_scratch.py"
    main_ref=$(git -C "$repo" rev-parse --verify --quiet "${PR_REMOTE:-origin}/main") || main_ref=""
    if [ -n "$main_ref" ] && ! git -C "$repo" diff --quiet "$main_ref" "$commit" -- test/utils.py test/conftest.py; then
        echo "WARNING: $ref changes test/utils.py or test/conftest.py (for example to enable a new module). Those changes"
        echo "         are replaced by this checkout's copy, so a new module may not be deployed or triggered."
        echo "         Use --harness=own, or merge this harness into the branch first."
    fi
else
    echo "Harness: $ref's own test/"
fi
if [ -f "$repo/test/test-harness.config.yaml" ]; then
    cp "$repo/test/test-harness.config.yaml" "$worktree/test/"
    if [ ! -f "$worktree/test/test_harness_config.py" ]; then
        echo "WARNING: $ref has no test/test_harness_config.py, so it ignores test-harness.config.yaml:"
        echo "         it runs in the current credentials' account only, without management accounts or prefixes."
    fi
else
    echo "No test/test-harness.config.yaml: the current credentials' account is used for everything"
fi

# 3. workload stack (check only; deploy it with test/workload-stacks/deploy-workload.sh)
if [ -n "$WORKLOAD_STACK" ]; then
    status=$(aws cloudformation describe-stacks --stack-name "$WORKLOAD_STACK" --query 'Stacks[0].StackStatus' --output text 2>/dev/null)
    case $status in
        CREATE_COMPLETE|UPDATE_COMPLETE) echo "Workload stack $WORKLOAD_STACK: $status" ;;
        *) echo "Workload stack $WORKLOAD_STACK is ${status:-missing}. Tests that need workload data may fail."
           echo "Deploy it with: test/workload-stacks/deploy-workload.sh" ;;
    esac
fi

{
    echo "profile: $HARNESS_PROFILE"
    echo "ref: $ref"
    echo "commit: $commit"
    echo "started: $since"
} > "$results/run-info.txt"

# 4. rebaseline: remove the stacks, deploy the baseline fresh, then test the PR as an update over it
if [ "$REBASELINE" = ask ]; then
    if [ ! -t 0 ]; then
        echo "rebaseline: ask needs a terminal. Set rebaseline: yes or no for unattended runs."; exit 1
    fi
    read -r -p "Remove the test stacks and redeploy baseline $BASELINE before testing $ref? (y/N): " answer
    [[ "$answer" =~ ^[Yy]$ ]] && REBASELINE=yes || { REBASELINE=no; echo "Rebaseline skipped: testing over the current stacks"; }
fi
rebaselined=plain
if [ "$REBASELINE" = yes ]; then
    if git -C "$repo" ls-remote --exit-code --heads "${PR_REMOTE:-origin}" "$BASELINE" >/dev/null 2>&1; then
        git -C "$repo" fetch --quiet "${PR_REMOTE:-origin}" "$BASELINE" || { echo "Cannot fetch baseline $BASELINE"; exit 1; }
        base_commit=$(git -C "$repo" rev-parse FETCH_HEAD)
    else
        base_commit=$(git -C "$repo" rev-parse --verify --quiet "$BASELINE^{commit}") || { echo "Unknown baseline: $BASELINE"; exit 1; }
    fi
    base_worktree=$(mktemp -d "${TMPDIR:-/tmp}/cid-pr-baseline-XXXXXX")
    git -C "$repo" worktree add --quiet --detach "$base_worktree" "$base_commit" || exit 1
    # The baseline branch may predate the config file support, so it is deployed with this checkout's harness.
    (cd "$repo/test" && tar cf - --exclude ./results --exclude ./__pycache__ .) | (cd "$base_worktree/test" && tar xf -) || exit 1
    echo "baseline: $BASELINE ($base_commit)" >> "$results/run-info.txt"
    echo "Baseline $BASELINE ($base_commit) in $base_worktree: removing the test stacks, then deploying it fresh"
    (
        cd "$base_worktree" || exit 1
        "$PYTHON" test/baseline.py teardown && ./test/run-test-from-scratch.sh --deploy-only
    ) 2>&1 | tee "$results/baseline.log"
    if [ "${PIPESTATUS[0]}" -ne 0 ]; then
        echo "baseline: FAILED" >> "$results/run-info.txt"
        echo "Baseline $BASELINE did not deploy; the PR test was not run. See $results/baseline.log"
        (cd "$repo/test" && "$PYTHON" collect_results.py "$results" --since "$since")
        exit 1
    fi
    echo "baseline: deployed" >> "$results/run-info.txt"
    rebaselined=rebaselined
fi
# The PR run's config: no baseline/rebaseline keys (older loaders reject them); after a rebaseline, no teardown first.
if [ -f "$repo/test/test-harness.config.yaml" ]; then
    (cd "$repo/test" && "$PYTHON" test_harness_config.py --write-run-config "$worktree/test/test-harness.config.yaml" $rebaselined) || exit 1
fi

# 5. run (the test Lambdas run here, not in the worktree: the run config has them removed)
[ -n "${POST_TEST_LAMBDA:-}" ] && post_due=yes
if [ -n "${PRE_TEST_LAMBDA:-}" ]; then
    "$PYTHON" "$repo/test/hooks.py" pre 2>&1 | tee "$results/pre-test.log"
    [ "${PIPESTATUS[0]}" -eq 0 ] || { echo "ERROR: pre-test Lambda failed; the test was not run"; exit 1; }
fi
(cd "$worktree" && PYTEST_ADDOPTS="--junitxml=$results/junit.xml -rA ${PYTEST_ADDOPTS:-}" \
    ./test/run-test-from-scratch.sh ${pass_args[@]+"${pass_args[@]}"}) 2>&1 | tee "$results/run.log"
echo "finished: $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$results/run-info.txt"
post_test

# 6. summary
(cd "$repo/test" && "$PYTHON" collect_results.py "$results" --since "$since")
rc=$?
echo
cat "$results/summary.md"
[ -z "$post_failed" ] || rc=1
exit $rc
