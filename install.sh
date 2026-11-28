#!/bin/sh
# Installs claude-conf into the user's Claude Code config (~/.claude): imports CLAUDE.md,
# links the agents and skills. Idempotent: re-run after a pull. Never touches a file or a
# link it did not create: an agent or skill of the same name that is not a link into this
# clone is kept, and said.
set -eu
src=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
case $src in *[[:space:]]*)
  echo "claude-conf: clone path has whitespace, CLAUDE.md imports cannot reference it: $src" >&2
  exit 1 ;;
esac
dst=${CLAUDE_CONFIG_DIR:-$HOME/.claude}
mkdir -p "$dst/agents" "$dst/skills"

line="@$src/CLAUDE.md"
f=$dst/CLAUDE.md
touch "$f"
if ! grep -qxF "$line" "$f"; then
  [ -s "$f" ] && [ "$(tail -c1 "$f" | wc -l)" -eq 0 ] && echo >> "$f"   # no final newline
  printf '%s\n' "$line" >> "$f"
fi

link() { # <source> <target>
  if [ ! -e "$2" ] && [ ! -L "$2" ]; then ln -s "$1" "$2"
  elif [ -L "$2" ] && case $(readlink "$2") in "$src"/*) true ;; *) false ;; esac; then
    ln -sfn "$1" "$2"
  else echo "claude-conf: kept $2 (not a link into $src)" >&2; fi
}
for a in "$src"/agents/*.md; do [ -e "$a" ] || continue; link "$a" "$dst/agents/${a##*/}"; done
for s in "$src"/skills/*/; do [ -d "$s" ] || continue; s=${s%/}; link "$s" "$dst/skills/${s##*/}"; done
echo "claude-conf: installed from $src into $dst"
