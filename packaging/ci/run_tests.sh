#!/bin/bash
# Runs the tests in a folder. Failures are shown on the build's public page (the full log needs a sign-in). Only the
# failed tests get one more try, for build computers that are briefly too busy; a real failure still stops the build.
#   bash packaging/ci/run_tests.sh pi-hub
cd "$1" || exit 1
shift  # (anything after the folder: only these tests)
log=$(mktemp)
show() { { grep -E "^(FAILED|ERROR)" "$log"; grep -E "^E  " "$log" | grep -vE '^E +([?]|[+] |- |$)'; } | cut -c1-300 | head -40 |
  while IFS= read -r l; do echo "::$1::$2 $l"; done; }
python -m pytest -q -rfE "$@" > "$log" 2>&1; code=$?
cat "$log"
[ $code = 0 ] && exit 0
show warning "first try:"
python -m pytest -q -rfE --last-failed --last-failed-no-failures none "$@" > "$log" 2>&1; code=$?
cat "$log"
if [ $code != 0 ]; then show error "failed twice:"; echo "::error::tests failed in $(basename "$PWD") (code $code)"; exit 1; fi
echo "::warning::some tests in $(basename "$PWD") only passed on the second try"
