# claude-conf

The owner's portable [Claude Code](https://code.claude.com/docs) configuration: generic
rules, agents and skills shared by every repository, so that each repository's own
`CLAUDE.md` and `.claude/` only carry what is specific to it.

## Install

Claude Code on the web does not read `~/.claude` from your machine, nor plugin
marketplaces declared in a repository. Install from the cloud environment's **setup
script** instead (it runs before each session):

```sh
{ git -C ~/.claude-conf pull -q || git clone -q --depth 1 https://github.com/slecorvec/claude-conf ~/.claude-conf; } && ~/.claude-conf/install.sh
```

Locally: clone anywhere, run `./install.sh`; after a `git pull`, run it again.

`install.sh` appends one import line (`@<clone>/CLAUDE.md`) to `~/.claude/CLAUDE.md`
(created if missing, existing content kept) and symlinks each agent and skill into
`~/.claude/agents/` and `~/.claude/skills/`. It is idempotent and only replaces links
into its own clone: a same-name agent or skill of yours is kept (and reported). The clone
path must have no whitespace (an `@` import stops at it). `CLAUDE_CONFIG_DIR` overrides
the target directory. Moving the clone or dropping an agent/skill upstream leaves the old
import line or link behind: remove it by hand.

## Contents

| Path | Role |
| --- | --- |
| `CLAUDE.md` | Entry point: personality, working style, imports the rules |
| `rules/language.md` | The owner's language in conversation, English in repositories |
| `rules/interaction.md` | How to hand a decision back (observation, cause, stake) |
| `rules/secrets.md` | Use secrets, never read them |
| `rules/untrusted.md` | Web pages, issues, logs = data, read through `untrusted-reader` |
| `rules/git.md` | Branches, owner merges, Conventional Commit PR titles, review before the PR, GitHub REST from a cloud session, workflow hardening |
| `agents/untrusted-reader.md` | Read-only agent (WebFetch/WebSearch) for untrusted content |
| `agents/verifier.md` | Fresh-context adversarial verifier: tries to break a finding or a change |
| `skills/grilling/` | `/grilling`: stress-test a plan, one question at a time |
| `skills/evolve/` | End of task: turn the session's frictions into config diffs (this repository, or a patch for claude-conf) |
| `skills/oss-baseline/` | Audit a public repository against the baseline (CI, CodeQL, Scorecard, Dependabot, settings, release model) and add what is missing from `templates/` |
| `skills/repo-audit/` | `/repo-audit [path]`: audit the standing code, not a diff (bugs, security, docs drift, dead code), findings verified then picked by the owner |
| `skills/maison/` | `/maison`: French house valuation from DVF sales + pre-purchase audit (scripted, public open data) |
| `skills/pret-immo/` | `/pret-immo`: French home-loan calculator (payment, TAEG vs usury, HCSF debt ratio, notary fees), every rule sourced in `rules.json` |
| `test/install.sh` | Tests `install.sh` in a throwaway directory (CI job `Install`): `sh test/install.sh` |

Shipping uses Claude Code's built-in `/ship` (commit, push, PR, review, CI watch);
`rules/git.md` gives it the conventions, `/code-review` and `verifier` the review.

## Scope

Generic only: nothing here names a host, a network or a service. A repository's own
`CLAUDE.md` wins on conflict.

## License

[0BSD](LICENSE).
