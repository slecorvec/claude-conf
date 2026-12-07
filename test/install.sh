#!/bin/sh
# Tests install.sh in a throwaway config directory: fresh install, the user's own files
# kept, every import and link resolving, idempotent re-run. Usage: sh test/install.sh
set -eu
src=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
dst=$(mktemp -d)
trap 'rm -rf "$dst"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }
snapshot() { (cd "$dst" && find . -printf '%y %p %l\n' | sort && cat CLAUDE.md); }

# The user's own content: a CLAUDE.md without a final newline, a skill of the same name.
printf 'mine' > "$dst/CLAUDE.md"
own=$(for s in "$src"/skills/*/; do basename "$s"; break; done)
mkdir -p "$dst/skills/$own" && touch "$dst/skills/$own/SKILL.md"

CLAUDE_CONFIG_DIR=$dst sh "$src/install.sh" 2> "$dst.err" || fail "install.sh exited non-zero"
grep -q "kept $dst/skills/$own" "$dst.err" || fail "same-name skill not reported as kept"
rm -f "$dst.err"

[ "$(cat "$dst/CLAUDE.md")" = "mine
@$src/CLAUDE.md" ] || fail "CLAUDE.md: user content not kept or import line wrong"
if [ -L "$dst/skills/$own" ] || [ ! -e "$dst/skills/$own/SKILL.md" ]; then
  fail "user's own skill $own replaced"
fi

for a in "$src"/agents/*.md; do
  [ "$(readlink "$dst/agents/${a##*/}")" = "$a" ] || fail "agent ${a##*/} not linked"
done
for s in "$src"/skills/*/; do
  s=${s%/}; n=${s##*/}; [ "$n" = "$own" ] && continue
  [ "$(readlink "$dst/skills/$n")" = "$s" ] || fail "skill $n not linked"
  [ -f "$dst/skills/$n/SKILL.md" ] || fail "skill $n has no SKILL.md"
done

# Every @import of CLAUDE.md resolves (a renamed rule breaks the loaded config silently).
grep -o '^@[^ ]*' "$src/CLAUDE.md" | while read -r i; do
  [ -f "$src/${i#@}" ] || fail "CLAUDE.md imports missing ${i#@}"
done

before=$(snapshot)
CLAUDE_CONFIG_DIR=$dst sh "$src/install.sh" 2>/dev/null || fail "re-run exited non-zero"
[ "$(snapshot)" = "$before" ] || fail "re-run changed the installed state"

echo "install.sh: ok"
