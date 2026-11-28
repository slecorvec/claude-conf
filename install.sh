#!/bin/sh
# Installs claude-conf into the user's Claude Code config (~/.claude): imports CLAUDE.md,
# links the agents and skills. Idempotent: re-run after a pull; never overwrites a file it
# did not create (an existing non-link agent or skill of the same name is kept, and said).
set -eu
src=$(cd "$(dirname "$0")" && pwd)
dst=${CLAUDE_CONFIG_DIR:-$HOME/.claude}
mkdir -p "$dst/agents" "$dst/skills"

line="@$src/CLAUDE.md"
touch "$dst/CLAUDE.md"
grep -qxF "$line" "$dst/CLAUDE.md" || printf '%s\n' "$line" >> "$dst/CLAUDE.md"

link() { # <source> <target>
  if [ -L "$2" ] || [ ! -e "$2" ]; then ln -sfn "$1" "$2"
  else echo "claude-conf: kept $2 (exists, not a link)" >&2; fi
}
for a in "$src"/agents/*.md; do link "$a" "$dst/agents/${a##*/}"; done
for s in "$src"/skills/*/; do s=${s%/}; link "$s" "$dst/skills/${s##*/}"; done
echo "claude-conf: installed from $src into $dst"
