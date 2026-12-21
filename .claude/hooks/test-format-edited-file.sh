#!/usr/bin/env bash
# Tests for format-edited-file.mjs, the PostToolUse formatting hook.
# Feeds the hook synthetic hook input for temporary files (with spaces in their paths),
# checks exit codes, output and file contents, then deletes every file it created.
# Uses FORMAT_HOOK_* overrides only to simulate unavailable formatters.
#
# Usage (from anywhere): bash .claude/hooks/test-format-edited-file.sh
# Needs: Node, backend venv with Ruff, frontend node_modules. Exit 0 when all cases pass.

cd "$(dirname "$0")/../.." || exit 1
R="$(pwd -W 2>/dev/null || pwd)"
H=".claude/hooks/format-edited-file.mjs"
B="backend/hook test tmp"
F="frontend/src/hook test tmp"
OUT="$(mktemp)"
ERR="$(mktemp)"
mkdir -p "$B" "$F"
trap 'rm -rf "$B" "$F" "$OUT" "$ERR"' EXIT

pass=0
fail=0
check() {
  if [ "$1" = "$2" ]; then
    echo "PASS  $3"
    pass=$((pass + 1))
  else
    echo "FAIL  $3 (expected '$2', got '$1')"
    fail=$((fail + 1))
  fi
}
# run <repo-relative path> [VAR=value ...]: run the hook for one file, print its exit code
run() {
  local file="$1"
  shift
  printf '{"tool_name":"Edit","tool_input":{"file_path":"%s"}}' "$R/$file" |
    env CLAUDE_PROJECT_DIR="$R" "$@" node "$H" >"$OUT" 2>"$ERR"
  echo $?
}

printf 'x = {  "a":1}\n' >"$B/ok file.py"
check "$(run "$B/ok file.py")" 0 "backend .py exits 0"
check "$(cat "$B/ok file.py")" 'x = {"a": 1}' "backend .py formatted by Ruff"

printf 'const a = {b:1}\n' >"$F/ok file.ts"
check "$(run "$F/ok file.ts")" 0 "frontend .ts exits 0"
check "$(cat "$F/ok file.ts")" 'const a = { b: 1 };' "frontend .ts formatted by Prettier"

before="$(git hash-object CLAUDE.md)"
check "$(run CLAUDE.md)" 0 "out-of-scope file exits 0"
check "$(git hash-object CLAUDE.md)" "$before" "out-of-scope file unchanged"

check "$(run backend/.env)" 0 "protected path skipped"
check "$(wc -c <"$OUT" | tr -d ' ')" 0 "protected path produces no output"

check "$(run "$B/ok file.py" FORMAT_HOOK_RUFF="$R/missing/ruff")" 0 "unavailable Ruff exits 0"
grep -q "was NOT formatted" "$OUT"
check $? 0 "unavailable Ruff warns NOT formatted"
check "$(run "$F/ok file.ts" FORMAT_HOOK_PRETTIER="$R/missing/prettier.cjs")" 0 "unavailable Prettier exits 0"
grep -q "was NOT formatted" "$OUT"
check $? 0 "unavailable Prettier warns NOT formatted"

printf 'def f(:\n' >"$B/bad file.py"
check "$(run "$B/bad file.py")" 2 "Ruff failure exits 2"
grep -q "Ruff failed" "$ERR"
check $? 0 "Ruff failure reported on stderr"
check "$(cat "$B/bad file.py")" 'def f(:' "failed file left as written"

printf 'export const Y = () => <div>\n' >"$F/bad file.tsx"
check "$(run "$F/bad file.tsx")" 2 "Prettier failure exits 2"
grep -q "Prettier failed" "$ERR"
check $? 0 "Prettier failure reported on stderr"

echo "hook tests: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
