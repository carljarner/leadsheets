#!/bin/bash
# Tests of the accounts, the one part of the site where a mistake would show
# somebody else's things without anyone noticing. Everything runs on made up
# data in a temporary folder, with a stand-in for Scaleway, so no mail is sent
# and ./data isn't touched. Run from anywhere:
#
#   tests/run.sh                    all of them, side by side (under a minute)
#   tests/run.sh accounts site      just those
#   SHOTS=<folder> tests/run.sh browser    also saves pictures of the pages
#
#   accounts  accounts.py, vault.py and user_store.py, with a clock of its own
#   site      the running app: who can get at what, limits, mails, deleting
#   browser   the pages in Chromium (Playwright from the npx cache)
set -u
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1 REPO=$PWD PYTHON="$PWD/.venv/bin/python"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

names=(); pids=()
for name in ${@:-accounts site browser}; do
  mkdir "$TMP/$name"
  if [ -f "tests/$name.mjs" ]; then run=(node "tests/$name.mjs"); else run=("$PYTHON" "tests/test_$name.py"); fi
  TMP="$TMP/$name" "${run[@]}" > "$TMP/$name.out" 2>&1 &
  names+=("$name"); pids+=($!)
done
failed=0
for i in "${!pids[@]}"; do
  wait "${pids[$i]}" || failed=1
  echo "── ${names[$i]}"; cat "$TMP/${names[$i]}.out"
done
[ $failed = 0 ] && echo "All passed." || echo "SOMETHING FAILED."
exit $failed
