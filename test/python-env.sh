#!/bin/bash
# Sourced by the harness scripts: picks one Python and makes every python/python3/pip/pip3 call use it.
#
#   . "$(dirname "$0")/python-env.sh"      then use "$PYTHON" (or plain python3: it is the same interpreter)
#
# Which Python, first match wins:
#   1. PYTHON from the environment (pr-test.sh exports it, so runs in its temporary clone use the same one)
#   2. python: in test/test-harness.config.yaml (top-level key; absolute, ~/..., or relative to the repo root)
#   3. <repo>/.venv/bin/python, if it has boto3, pytest and PyYAML. Create it once with:
#        python3.14 -m venv .venv && .venv/bin/pip install -r test/requirements.txt
#   4. python3 from PATH, exactly as before this file existed (no wrappers)
#
# The repo's build scripts call python3 and pip3 by name (boto3-layer-build.sh installs with pip3 and imports
# with python3), and on a machine where those are different Pythons the build fails. So this puts a directory
# of small wrappers first on PATH: python and python3 run "$PYTHON", pip and pip3 run "$PYTHON" -m pip.
_here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
_repo=$(git -C "$_here" rev-parse --show-toplevel 2>/dev/null)
if [ -z "${PYTHON:-}" ] && [ -f "$_here/test-harness.config.yaml" ]; then
    # Read without Python (it is what we are choosing): a top-level "python: <path>", quotes and comment stripped
    PYTHON=$(sed -n -E 's/^python:[[:space:]]*//p' "$_here/test-harness.config.yaml" | head -1 \
        | sed -E 's/[[:space:]]+#.*$//; s/[[:space:]]+$//; s/^"(.*)"$/\1/; s/^'"'"'(.*)'"'"'$/\1/')
    case "$PYTHON" in
        '~'/*) PYTHON="$HOME/${PYTHON#'~/'}" ;;
        /*|'') ;;
        *) PYTHON="$_repo/$PYTHON" ;;
    esac
    [ -n "$PYTHON" ] && _python_from="python: in $_here/test-harness.config.yaml"
fi
if [ -z "${PYTHON:-}" ] && [ -x "$_repo/.venv/bin/python" ] \
        && "$_repo/.venv/bin/python" -c 'import boto3, pytest, yaml' 2>/dev/null; then
    PYTHON="$_repo/.venv/bin/python"
fi
if [ -z "${PYTHON:-}" ]; then
    # Nothing chosen: behave as these scripts always have and use python3 from PATH (no wrappers, no version check).
    PYTHON=$(command -v python3) || { echo "python3 not found on PATH" >&2; exit 1; }
    export PYTHON
    unset _here _repo
    return 0
fi
if [ ! -x "$PYTHON" ]; then
    echo "No Python at $PYTHON${_python_from:+ (from $_python_from)}. Fix that setting, or create the repo venv:" >&2
    echo "  python3.14 -m venv .venv && .venv/bin/pip install -r test/requirements.txt" >&2
    exit 1
fi
if ! "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 12))'; then
    echo "$PYTHON is $("$PYTHON" -V 2>&1); the harness needs Python 3.12 or later (3.14 recommended)." >&2
    exit 1
fi
export PYTHON

# The wrappers read $PYTHON when they run, so one directory serves concurrent runs that use different Pythons.
_shim="${TMPDIR:-/tmp}/cid-harness-python-$(id -u)"
if [ ! -x "$_shim/pip3" ]; then
    mkdir -p "$_shim"
    for _n in python python3; do printf '#!/bin/sh\nexec "${PYTHON:?}" "$@"\n' > "$_shim/$_n"; done
    for _n in pip pip3; do printf '#!/bin/sh\nexec "${PYTHON:?}" -m pip "$@"\n' > "$_shim/$_n"; done
    chmod 755 "$_shim"/python "$_shim"/python3 "$_shim"/pip "$_shim"/pip3
fi
case ":$PATH:" in
    *":$_shim:"*) ;;
    *) PATH="$_shim:$PATH" ;;
esac
export PATH
unset _here _repo _shim _n _python_from
