#!/bin/sh
# Installs claude-conf into the user's Claude Code config (~/.claude): imports CLAUDE.md,
# links the agents and skills, adds the self-review Stop hook to settings.json. Idempotent:
# re-run after a pull. Never touches a file or a link it did not create: an agent or skill of
# the same name that is not a link into this clone is kept, and said; settings.json keeps
# everything it holds.
set -eu
src=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
case $src in *[[:space:]]*)
  echo "claude-conf: clone path has whitespace, CLAUDE.md imports cannot reference it: $src" >&2
  exit 1 ;;
esac
dst=${CLAUDE_CONFIG_DIR:-$HOME/.claude}
mkdir -p "$dst/agents" "$dst/skills"
dst=$(CDPATH='' cd -- "$dst" && pwd)   # one spelling, or the hook would be added twice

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

# The hook only goes with our own self-review skill, not with a same-name one that was kept.
# Written to a temporary file, then moved: a failed write cannot truncate the settings. The
# move targets the real file, so a settings.json that is a link (dotfiles) stays one.
add_hook() { # <settings.json> <command>
  real=$(readlink -f "$1") && [ -n "$real" ] || return 1
  old=''; if [ -e "$real" ]; then old=$(cat "$real") || return 1; fi
  case $old in *[![:space:]]*) ;; *) old='{}' ;; esac   # missing or blank
  new=$(printf '%s\n' "$old" | jq --arg c "$2" '
    if any(.hooks.Stop[]?.hooks[]?; .command == $c) then empty
    else .hooks.Stop += [{hooks: [{type: "command", command: $c}]}] end') || return 1
  [ -n "$new" ] || return 0   # already there
  [ ! -e "$real" ] || [ -w "$real" ] || return 1
  tmp=$real.claude-conf.$$
  if { [ ! -e "$real" ] || cp -p "$real" "$tmp"; } && printf '%s\n' "$new" > "$tmp" &&
    jq -e . "$tmp" > /dev/null && mv "$tmp" "$real"; then return 0; fi
  rm -f "$tmp"; return 1
}
if [ "$(readlink "$dst/skills/self-review")" = "$src/skills/self-review" ]; then
  add_hook "$dst/settings.json" "\"$dst/skills/self-review/gate.sh\"" 2> /dev/null ||
    echo "claude-conf: $dst/settings.json left as is (needs jq and a writable, valid settings file): no self-review hook" >&2
fi
echo "claude-conf: installed from $src into $dst"
