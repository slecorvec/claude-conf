#!/bin/sh
# Tests sync.sh between throwaway repositories. Usage: sh test/sync.sh [scenario]...
# shellcheck disable=SC2317,SC2329  # the t_* functions are called as "t_$s"
set -eu
here=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.invalid \
  GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.invalid
fail() { echo "FAIL: $s: $*" >&2; exit 1; }

# A made-up claude-conf with two versions.
src=$tmp/src; export CLAUDE_CONF_SRC="$src"
git init -q "$src"
mkdir -p "$src/rules" "$src/skills/s"
echo one > "$src/rules/a.md"; echo gone > "$src/rules/old.md"; echo no > "$src/rules/unlisted.md"
mkdir "$src/agents"; echo agent > "$src/agents/g.md"
echo skill > "$src/skills/s/SKILL.md"; echo run > "$src/skills/s/run.sh"; chmod +x "$src/skills/s/run.sh"
cp "$here/sync.sh" "$src/sync.sh"
git -C "$src" add -A; git -C "$src" commit -qm v1; v1=$(git -C "$src" rev-parse HEAD)
echo two > "$src/rules/a.md"; rm "$src/rules/old.md"; echo new > "$src/skills/s/new.md"
echo '# v2' >> "$src/sync.sh"
git -C "$src" add -A; git -C "$src" commit -qm v2; v2=$(git -C "$src" rev-parse HEAD)

repo() { # [list line]...: a repository with its list, current directory
  git init -q "$tmp/$s"; cd "$tmp/$s"; mkdir -p .claude/rules
  echo mine > .claude/rules/own.md
  printf '%s\n' "# files from claude-conf" "$@" > .claude/claude-conf.txt
}
run() { "$here/sync.sh" "$@" > "$tmp/$s.log" 2>&1; }
ok() { run "$@" || { cat "$tmp/$s.log" >&2; fail "sync.sh $*: exited non-zero"; }; }
refused() { # <expected message> [argument]...
  m=$1; shift
  if run "$@"; then fail "sync.sh $*: accepted, expected: $m"; fi
  grep -q -- "$m" "$tmp/$s.log" || { cat "$tmp/$s.log" >&2; fail "sync.sh $*: no message: $m"; }
}
state() { find .claude -type f -exec cksum {} + | sort; }

t_first() {
  repo rules/a.md skills/s/
  refused "no commit line"
  ok --update "$v1"
  [ "$(cat .claude/rules/a.md .claude/skills/s/SKILL.md)" = "one
skill" ] || fail "files not copied"
  [ -x .claude/skills/s/run.sh ] || fail "executable bit lost"
  [ ! -e .claude/rules/unlisted.md ] || fail "unlisted file copied"
  grep -qx "commit $v1" .claude/claude-conf.txt || fail "commit not written"
  grep -q '^# files' .claude/claude-conf.txt || fail "comment lost"
  ok --check
}
t_drift() {
  repo rules/a.md skills/s; ok --update "$v1"
  rm .claude/rules/a.md; refused "missing: .claude/rules/a.md" --check
  ok; ok --check
  chmod -x .claude/skills/s/run.sh; refused "modified: .claude/skills/s/run.sh" --check
  chmod +x .claude/skills/s/run.sh
  echo edited > .claude/rules/a.md; refused "modified: .claude/rules/a.md" --check
  rm .claude/skills/s/SKILL.md; before=$(state)
  refused "differs: .claude/rules/a.md"
  refused "differs: .claude/rules/a.md" --update
  [ "$(state)" = "$before" ] || fail "something written in spite of the conflict"
  rm .claude/rules/a.md; ok --update; ok --check
}
t_update() {
  repo rules/a.md rules/old.md skills/s sync.sh; ok --update "$v1"
  refused "rules/old.md does not exist" --update
  repo "commit $v1" rules skills/s sync.sh; ok
  .claude/sync.sh --update > "$tmp/$s.log" 2>&1 || fail "the copied script cannot update itself"
  grep -q ' v2$' "$tmp/$s.log" || fail "changes not listed"
  tail -1 .claude/sync.sh | grep -qx '# v2' || fail "sync.sh not updated"
  [ "$(cat .claude/rules/a.md .claude/skills/s/new.md)" = "two
new" ] || fail "changed or new file not copied"
  [ ! -e .claude/rules/old.md ] || fail "file gone from claude-conf still there"
  [ "$(cat .claude/rules/own.md)" = mine ] || fail "the repository's own rule touched"
  ok --check
}
t_squashed() { # the pinned commit is unknown to claude-conf, the content is the same
  repo rules/a.md; ok --update
  echo "commit 1234567890123456789012345678901234567890
rules/a.md" > .claude/claude-conf.txt
  refused "has no commit" --check
 ok --update; grep -q "squashed" "$tmp/$s.log" || fail "unknown pinned commit not said"
  grep -qx "commit $v2" .claude/claude-conf.txt || fail "commit not written"
}
t_parents() { # a parent that is a link or a file: refused before anything is written
  repo agents rules; mkdir "$tmp/out"; rm -r .claude/rules
  ln -s "$tmp/out" .claude/rules
  refused "differs: .claude/rules/a.md" --update "$v1"
  [ -z "$(ls "$tmp/out")" ] || fail "written through a linked directory"
  rm .claude/rules; echo file > .claude/rules
  refused "differs: .claude/rules/a.md" --update "$v1"
  [ ! -e .claude/agents ] || fail "something written in spite of the conflict"
}
t_unwritable() { # a failed copy is an error, and the same command finishes the work
  [ "$(id -u)" != 0 ] || return 0
  repo rules/a.md; ok --update "$v1"
  chmod a-w .claude/rules; refused "cannot write" --update
  chmod u+w .claude/rules
  grep -qx "commit $v1" .claude/claude-conf.txt || fail "commit moved in spite of the failure"
  ok --update; ok --check
}
t_blind() { # a comparison that cannot run is a failed check, not a passed one
  repo rules/a.md; ok --update; echo edited > .claude/rules/a.md
  mkdir "$tmp/stub"; printf '#!/bin/sh\nexit 1\n' > "$tmp/stub/paste"; chmod +x "$tmp/stub/paste"
  if PATH=$tmp/stub:$PATH "$here/sync.sh" --check > "$tmp/$s.log" 2>&1; then fail "check passed blind"; fi
  grep -q "cannot compare" "$tmp/$s.log" || fail "no message: cannot compare"
}
t_autocrlf() { # the copies are the exact bytes of claude-conf, whatever git converts
  repo rules/a.md; export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.autocrlf GIT_CONFIG_VALUE_0=true
  ok --update; ok --check
}
t_bad_list() {
  repo ../x; refused "invalid line" --update
  repo CLAUDE.md; refused "only rules/" --update
  repo "commit nothex" rules; refused "invalid line" --update
  repo rules/none.md; refused "does not exist" --update
  repo rules; refused "unknown claude-conf ref" --update nope
  mv .claude/claude-conf.txt list; ln -s ../list .claude/claude-conf.txt; refused "is a link" --update
  rm .claude/claude-conf.txt
  repo rules/a.md
  ln -s "$src/rules/a.md" .claude/rules/a.md
  refused "differs: .claude/rules/a.md" --update
}

[ $# != 0 ] || set -- first drift update squashed parents unwritable blind autocrlf bad_list
pids=''
for s in "$@"; do ("t_$s") & pids="$pids $!"; done
rc=0
for p in $pids; do wait "$p" || rc=1; done
[ "$rc" = 0 ] && echo "sync.sh: ok"
exit "$rc"
