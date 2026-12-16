#!/bin/bash
# Run the from-scratch test against one branch or pull request, without touching your working copy.
#
#   test/pr-test.sh <branch | pr/<number>> [--keep-worktree] [--no-teardown]
#
#   test/pr-test.sh my-feature-branch
#   test/pr-test.sh pr/512                # fetches refs/pull/512/head from $PR_REMOTE (default: origin)
#
# Steps:
#   1. Check the ref out into a temporary git worktree.
#   2. Copy test/test-harness.config.yaml into it (the file is gitignored, so the worktree has none).
#   3. If the config sets workload_stack, check that the test workload stack exists (see test/workload-stacks).
#   4. Run test/run-test-from-scratch.sh in the worktree; pytest writes junit.xml.
#   5. Write test/results/<ref>-<time>/summary.md: test results and CloudFormation failures (read-only).
#
# Exit code: 0 when every test passed and no stack failed, 1 otherwise.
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
pass_args=()
for arg in "$@"; do
    case $arg in
        --keep-worktree) keep=yes ;;
        *) pass_args+=("$arg") ;;
    esac
done

stamp=$(date -u +%Y%m%dT%H%M%SZ)
since=$(date -u +%Y-%m-%dT%H:%M:%SZ)
safe_ref=${ref//\//-}
results="$repo/test/results/$safe_ref-$stamp"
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
cleanup() {
    if [ "$keep" = no ]; then
        git -C "$repo" worktree remove --force "$worktree"
    else
        echo "Worktree kept: $worktree"
    fi
}
trap cleanup EXIT
echo "Testing $ref ($commit) in $worktree"
echo "Results: $results"

# 2. config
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
WORKLOAD_STACK=""
harness_cfg=$(cd "$repo/test" && python3 test_harness_config.py) || exit 1
eval "$harness_cfg"
if [ -n "$WORKLOAD_STACK" ]; then
    status=$(aws cloudformation describe-stacks --stack-name "$WORKLOAD_STACK" --query 'Stacks[0].StackStatus' --output text 2>/dev/null)
    case $status in
        CREATE_COMPLETE|UPDATE_COMPLETE) echo "Workload stack $WORKLOAD_STACK: $status" ;;
        *) echo "Workload stack $WORKLOAD_STACK is ${status:-missing}. Tests that need workload data may fail."
           echo "Deploy it with: test/workload-stacks/deploy-workload.sh" ;;
    esac
fi

# 4. run
{
    echo "ref: $ref"
    echo "commit: $commit"
    echo "started: $since"
} > "$results/run-info.txt"
(cd "$worktree" && PYTEST_ADDOPTS="--junitxml=$results/junit.xml -rA ${PYTEST_ADDOPTS:-}" \
    ./test/run-test-from-scratch.sh ${pass_args[@]+"${pass_args[@]}"}) 2>&1 | tee "$results/run.log"
echo "finished: $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$results/run-info.txt"

# 5. summary
(cd "$repo/test" && python3 collect_results.py "$results" --since "$since")
rc=$?
echo
cat "$results/summary.md"
exit $rc
