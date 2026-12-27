#!/bin/sh
# Tests the self-review Stop hook on made-up transcripts, in a throwaway config directory.
# Usage: sh test/self-review-gate.sh
# shellcheck disable=SC2317,SC2329  # the t_* functions are called as "t_$s"
set -eu
src=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export CLAUDE_CONFIG_DIR="$tmp/conf"
new() { n=$1; t=$tmp/s$n.jsonl; : > "$t"; }   # a new session
use() { # <minute|later> <tool> <input JSON> [file]: one tool call, in the past or after every stop
  case $1 in later) set -- 2999-01-01T00:00 "$2" "$3" "${4:-$t}" ;; *) set -- "2020-01-01T00:$1" "$2" "$3" "${4:-$t}" ;; esac
  printf '{"type":"assistant","timestamp":"%s:00.000Z","message":{"content":[{"type":"tool_use","id":"x","name":"%s","input":%s}]}}\n' \
    "$1" "$2" "$3" >> "$4"
}
edit() { use "$1" Edit '{"file_path":"/repo/a.md"}'; }
stop() { # <expected: block|pass> <what> [stop_hook_active]
  out=$(printf '{"session_id":"s%s","transcript_path":"%s","stop_hook_active":%s}' \
    "$n" "$t" "${3:-false}" | "$src/skills/self-review/gate.sh") || out="exit $?"
  case $1:$out in
    pass: | block:*'"block"'*) ;;
    *) echo "FAIL: $2: expected $1, got: ${out:-nothing}" >&2; exit 1 ;;
  esac
}
# Moves the previous stop from now to 00:<minute>.
stopped_at() { s=$CLAUDE_CONFIG_DIR/self-review/s$n; read -r e _ < "$s"; echo "$e 2020-01-01T00:$1:00Z" > "$s"; }

# One function per scenario, each its own session: they run at the same time.
t_nudge() {
  stop pass "no edit"
  edit 01; stop block "edit not reviewed"
  stop pass "same edits, later turn"
  edit 02; stop block "new edit"
  edit 03; stop pass "fixes made while answering the nudge" true
  stop pass "those fixes, later turn"
}
t_reviewed() {
  edit 01; use 02 Skill '{"skill":"self-review"}'; edit 03
  stop pass "reviewed, then fixed"
  edit later; stop block "edit after a review of an earlier turn"
}
t_review_no_fix() {
  edit 01; stop block "edit not reviewed"; stopped_at 02
  use 03 Skill '{"skill":"self-review"}'; stop pass "reviewed, nothing to fix" true
  edit later; stop block "new edit after a review with no fix"
}
t_review_no_edit() {
  use 01 Skill '{"skill":"self-review"}'; stop pass "review of a deliverable with no file"
  edit later; stop block "edit in the turn after that review"
}
t_quoted() {
  edit 01
  echo '{"type":"user","timestamp":"2020-01-01T00:02:00.000Z","message":{"content":[{"type":"tool_result","content":"<command-name>/self-review</command-name>"}]}}' >> "$t"
  stop block "command quoted in a tool output"
}
t_typed() {
  edit 01
  echo '{"type":"user","timestamp":"2020-01-01T00:02:00.000Z","message":{"content":"<command-name>/self-review</command-name>"}}' >> "$t"
  stop pass "review typed by the user"
}
t_other_skill() {
  use 01 Skill '{"skill":"other"}'; edit 02; stop block "another skill is not a review"
}
t_scratch() {
  use 01 Write '{"file_path":"/tmp/x/draft.md"}'
  use 02 Write '{"file_path":"/home/u/.claude/projects/p/memory/m.md"}'
  stop pass "scratch and memory files"
}
t_subagent() {
  mkdir -p "${t%.jsonl}/subagents"
  use 01 Edit '{"file_path":"/repo/a.md"}' "${t%.jsonl}/subagents/agent-1.jsonl"
  stop block "edit made by a subagent"
}
t_noise() {
  echo '{"type":"attachment","timestamp":"2020-01-01T00:01:00.000Z","tools":[{"name":"Edit"}]}' >> "$t"
  echo 'not json "name":"Edit"' >> "$t"
  stop pass "tool schema and unreadable line"
  edit 02; stop block "edit next to an unreadable line"
}
t_space() { t="$tmp/with space.jsonl"; edit 01; stop block "space in the transcript path"; }
t_missing() { rm "$t"; stop pass "no transcript"; }
t_garbage() {
  out=$(echo garbage | "$src/skills/self-review/gate.sh") || out="exit $?"
  [ -z "$out" ] || { echo "FAIL: garbage input: $out" >&2; exit 1; }
}

pids=''
for s in nudge reviewed review_no_fix review_no_edit quoted typed other_skill scratch subagent noise space missing garbage; do
  (new "$s"; "t_$s") & pids="$pids $!"
done
rc=0
for p in $pids; do wait "$p" || rc=1; done
[ "$rc" = 0 ] && echo "self-review-gate: ok"
exit "$rc"
