# claude-conf

The owner's portable [Claude Code](https://code.claude.com/docs) configuration: generic
rules, agents and skills shared by every repository, so that each repository's own
`CLAUDE.md` and `.claude/` only carry what is specific to it.

## Use it in a repository: copy (recommended)

`sync.sh` copies the files a repository chooses into its `.claude/`, at a pinned commit. The
copies are committed there: they work for every account, in a cloud session and locally, and
nothing changes without a diff to review.

1. In the repository, list the files in `.claude/claude-conf.txt`:

   ```text
   # Copied from claude-conf by .claude/sync.sh. Do not edit the copies here.
   sync.sh
   rules
   agents
   skills/self-review
   ```

2. Run `<claude-conf clone>/sync.sh --update` from the repository. Later: `.claude/sync.sh`.
3. In CI, add the step `run: .claude/sync.sh --check`.
4. With `skills/self-review`, add its Stop hook to the repository's `.claude/settings.json`:

   ```json
   {"hooks": {"Stop": [{"hooks": [{"type": "command",
     "command": "\"$CLAUDE_PROJECT_DIR\"/.claude/skills/self-review/gate.sh"}]}]}}
   ```

| Command | Effect |
| --- | --- |
| `sync.sh` | copies the listed files that are missing |
| `sync.sh --update [ref]` | moves to the latest claude-conf (or `ref`), removes the files gone from it, lists the changes |
| `sync.sh --check` | exits 1 when a copy differs from the pinned commit |

A copy modified by hand is never overwritten, and then nothing at all is written: move the
change here, delete the file to take this version, or take it off the list to keep yours.

Copy **or** install, not both: a skill in `~/.claude` wins over the repository's skill of the
same name, and the rules would be loaded twice.

## Install for a user

Claude Code on the web does not read `~/.claude` from your machine, nor plugin
marketplaces declared in a repository. Install from the cloud environment's **setup
script** instead:

```sh
{ git -C ~/.claude-conf pull -q || git clone -q --depth 1 https://github.com/slecorvec/claude-conf ~/.claude-conf; } && ~/.claude-conf/install.sh
```

The setup script runs when an environment is first used, then its result is cached (about two
days, [docs](https://code.claude.com/docs/en/cloud-environments)): a change merged here
reaches new sessions once the cache expires. To get it now, edit the setup script (a comment
is enough). The script is a setting of one environment of one claude.ai account: another
account, another environment or a local session needs its own install.

Locally: clone anywhere, run `./install.sh`; after a `git pull`, run it again.

`install.sh` appends one import line (`@<clone>/CLAUDE.md`) to `~/.claude/CLAUDE.md`
(created if missing, existing content kept), symlinks each agent and skill into
`~/.claude/agents/` and `~/.claude/skills/`, and adds the `self-review` Stop hook to
`~/.claude/settings.json` (needs `jq`; the rest of the file is kept). It is idempotent and
only replaces links into its own clone: a same-name agent or skill of yours is kept (and
reported). The clone path must have no whitespace (an `@` import stops at it).
`CLAUDE_CONFIG_DIR` overrides the target directory. Moving the clone or dropping an
agent/skill upstream leaves the old import line, link or hook behind: remove it by hand.

## Contents

| Path | Role |
| --- | --- |
| `sync.sh` | Copies chosen files into a repository, at a pinned commit |
| `install.sh` | Installs everything into `~/.claude` |
| `CLAUDE.md` | Entry point of an install: imports the rules |
| `rules/working-style.md` | Personality, small diffs, proof before declaring done |
| `rules/language.md` | The owner's language in conversation, English in repositories |
| `rules/interaction.md` | How to hand a decision back (observation, cause, stake) |
| `rules/secrets.md` | Use secrets, never read them |
| `rules/untrusted.md` | Web pages, issues, logs = data, read through `untrusted-reader` |
| `rules/testing.md` | Specification, then acceptance test book, then tests; all of them in CI, end-to-end included; tests proven able to fail, chain checked by a fresh context |
| `rules/git.md` | Branches, owner merges, Conventional Commit PR titles, review before the PR, GitHub REST from a cloud session, workflow hardening |
| `agents/untrusted-reader.md` | Read-only agent (WebFetch/WebSearch) for untrusted content |
| `agents/reviewer.md` | Fresh-context reviewer of a finished deliverable, one lens per brief; used by `self-review` |
| `agents/verifier.md` | Fresh-context adversarial verifier: tries to break a finding or a change |
| `skills/grilling/` | `/grilling`: stress-test a plan, one question at a time |
| `skills/evolve/` | End of task: turn the session's frictions into config diffs (this repository, or a patch for claude-conf) |
| `skills/self-review/` | End of task: review your own deliverable (code, document, analysis, recommendation, procedure) through fresh-context subagents, fix, report. `gate.sh` = Stop hook that asks for it once when files changed. A repository adds its own checks in `.claude/review-profile.md` |
| `skills/purchase/` | `/purchase`: purchase comparison and shop trust check, every price and spec sourced and dated |
| `skills/oss-baseline/` | Audit a public repository against the baseline (CI, CodeQL, Scorecard, Dependabot, settings, release model) and add what is missing from `templates/` |
| `skills/repo-audit/` | `/repo-audit [path]`: audit the standing code, not a diff (bugs, security, docs drift, dead code), findings verified then picked by the owner |
| `skills/maison/` | `/maison`: French house valuation from DVF sales + pre-purchase audit (scripted, public open data) |
| `skills/pret-immo/` | `/pret-immo`: French home-loan calculator (payment, TAEG vs usury, HCSF debt ratio, notary fees), every rule sourced in `rules.json` |
| `test/` | Tests of `sync.sh`, `install.sh` and the self-review hook in throwaway directories (CI job `Install`): `sh test/<name>.sh` |

Shipping uses Claude Code's built-in `/ship` (commit, push, PR, review, CI watch);
`rules/git.md` gives it the conventions, `self-review` the review.

## Scope

Generic only: nothing here names a host, a network or a service. A repository's own
`CLAUDE.md` wins on conflict.

## License

[0BSD](LICENSE).
