#!/bin/sh
# Tests install.sh in a throwaway config directory: fresh install, the user's own files
# kept, every import and link resolving, idempotent re-run. Usage: sh test/install.sh
set -eu
src=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
dst=$(mktemp -d)
trap 'rm -rf "$dst"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }
snapshot() { (cd "$dst" && find . -printf '%y %p %l\n' | sort && cat CLAUDE.md settings.json); }

# The user's own content: a CLAUDE.md without a final newline, a skill of the same name,
# settings with a Stop hook.
printf 'mine' > "$dst/CLAUDE.md"
own=$(for s in "$src"/skills/*/; do basename "$s"; break; done)
mkdir -p "$dst/skills/$own" && touch "$dst/skills/$own/SKILL.md"
echo '{"theme":"dark","hooks":{"Stop":[{"hooks":[{"type":"command","command":"mine"}]}]}}' \
  > "$dst/settings.json"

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

hooks() { jq -r '.theme, .hooks.Stop[].hooks[].command' "$dst/settings.json"; }
[ "$(hooks)" = "dark
mine
\"$dst/skills/self-review/gate.sh\"" ] || fail "settings.json: own content lost or hook missing"
[ -x "$dst/skills/self-review/gate.sh" ] || fail "self-review hook not executable"

before=$(snapshot)
CLAUDE_CONFIG_DIR=$dst sh "$src/install.sh" 2>/dev/null || fail "re-run exited non-zero"
[ "$(snapshot)" = "$before" ] || fail "re-run changed the installed state"

# Hook already there: the file is not rewritten, whatever its layout. A link stays a link.
jq --indent 7 . "$dst/settings.json" > "$dst/dotfile" && ln -sf "$dst/dotfile" "$dst/settings.json"
before=$(cat "$dst/dotfile")
CLAUDE_CONFIG_DIR=$dst/ sh "$src/install.sh" 2>/dev/null || fail "linked settings: exited non-zero"
[ "$(cat "$dst/dotfile")" = "$before" ] || fail "settings rewritten although the hook was there"
echo '{"theme":"dark"}' > "$dst/dotfile"
CLAUDE_CONFIG_DIR=$dst sh "$src/install.sh" 2>/dev/null || fail "linked settings: exited non-zero"
[ -L "$dst/settings.json" ] || fail "settings.json link replaced by a file"
[ "$(jq -r '.theme, (.hooks.Stop | length)' "$dst/dotfile")" = "dark
1" ] || fail "hook not written through the link"

# A write that fails (disk full, simulated by a file size limit) leaves the settings whole.
jq -n '{theme: "dark", permissions: {allow: [range(2000) | "Bash(command \(.))"]}}' > "$dst/dotfile"
chmod 600 "$dst/dotfile"
before=$(cat "$dst/dotfile")
(trap '' XFSZ; ulimit -f 8; CLAUDE_CONFIG_DIR=$dst sh "$src/install.sh" 2>/dev/null) ||
  fail "failed write: exited non-zero"
[ "$(cat "$dst/dotfile")" = "$before" ] || fail "failed write: settings.json damaged"
[ -z "$(find "$dst" -name '*.claude-conf.*')" ] || fail "failed write: temporary file left"
CLAUDE_CONFIG_DIR=$dst sh "$src/install.sh" 2>/dev/null || fail "large settings: exited non-zero"
[ "$(jq '.hooks.Stop | length' "$dst/dotfile")" = 1 ] || fail "large settings: hook missing"
[ -n "$(find "$dst/dotfile" -perm 600)" ] || fail "settings.json: file mode changed"

# Settings that are not valid JSON are left alone, and the install still succeeds.
echo '{broken' > "$dst/settings.json"
CLAUDE_CONFIG_DIR=$dst sh "$src/install.sh" 2>/dev/null || fail "invalid settings.json: exited non-zero"
[ "$(cat "$dst/settings.json")" = '{broken' ] || fail "invalid settings.json overwritten"

echo "install.sh: ok"
