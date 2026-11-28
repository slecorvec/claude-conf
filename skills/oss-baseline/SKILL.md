---
name: oss-baseline
description: "Audit an open-source repository against the owner's baseline (CI with pinned actions, secret scan, CodeQL, OpenSSF Scorecard, Dependabot, SECURITY/CONTRIBUTING, issue forms and PR template, repository settings, a release model — admin-pushed tag or release-please) and add what is missing from the templates. Trigger on « audit open source », « mets ce repo aux standards », « prépare la publication », a new public repository, or /oss-baseline."
---

# OSS baseline

Reference implementation: `slecorvec/firefox-gotify` (admin-pushed tag model). Templates
sit next to this file in
`templates/`, at the path they take in a repository.

## 1. Audit

Read the repository (files, `git log`, and over REST with the owner's rights:
`gh api repos/<owner>/<repo>` for the merge settings, description, topics and
`security_and_analysis`, `…/rulesets`, `…/private-vulnerability-reporting`,
`…/vulnerability-alerts` (204 = on), `…/actions/permissions` and, if `selected`,
`…/actions/permissions/selected-actions`, `…/environments`). One row per item, status
`ok` / `missing` /
`deviates (how)`:

| Item | Baseline |
| --- | --- |
| License | `LICENSE` file, SPDX id in the package manifest if any |
| README | what it does, install, usage, how to run the tests, badges (CI, Scorecard) |
| `SECURITY.md` | private reporting through GitHub, supported versions, scope; reporting enabled |
| `CONTRIBUTING.md` | project rules, how to test; Conventional Commit PR titles with release-please |
| Issue forms, PR template | `templates/.github/ISSUE_TEMPLATE/`, `templates/.github/pull_request_template.md` |
| CI on pull requests | lint + tests + secret scan over the full history (gitleaks); workflow hardening of claude-conf `rules/git.md` |
| CodeQL, Scorecard | CodeQL on PRs + weekly; `ossf/scorecard-action`, `publish_results: true`, README badge |
| Dependabot | every ecosystem in the repo (github-actions included), alerts on, security updates on; with release-please: `commit-message: {prefix: chore, include: scope}` so its titles pass the PR-title check |
| Repository settings | description, topics, secret scanning + push protection, private vulnerability reporting, merge settings (step 3) |
| Actions policy | `allowed_actions: selected` → GitHub-owned allowed + one pattern per third-party action in use, else the workflow ends in `startup_failure` with no job (step 3) |
| Release model | one of the two below, never both |
| — admin-pushed tag | `release.yml` on `push: tags`: build, provenance attestation, GitHub release, store publish behind an environment with the owner as required reviewer, limited to `v*.*.*` tags; tag ruleset: only the admin role creates, moves or deletes `refs/tags/v*`; `CHANGELOG.md` by hand; `RELEASING.md` |
| — release-please | `templates/.github/workflows/release-please.yml`, `release-please-config.json`, `.release-please-manifest.json`, `pr-title.yml`; `CHANGELOG.md` written by it; squash merge, title = PR title. Its tags come from `GITHUB_TOKEN`: they trigger no tag workflow and are blocked by an admin-only tag ruleset |
| Ruleset on the default branch | PR required, required status checks = the CI jobs, no force-push, no deletion |
| Claude config | `CLAUDE.md` with layout, test command, done criterion; repository-specific only (the generic part is claude-conf) |

Report the table, then the list of changes you propose, cheapest first. A repository whose
default branch is force-pushed by a mirror gets no ruleset there: say so, do not add one.

Choosing the release model: the admin-pushed tag keeps the owner's hand on every release
and on the store credentials; release-please writes the changelog and the version but
needs the tag workflow chained to its output (or a PAT). Default: admin-pushed tag; a
repository that already has one model keeps it.

## 2. Add files (on approval)

Copy each missing template, then adapt it: placeholders `<owner>/<repo>`, the version file
in `extra-files` (`"type": "json"` + `jsonpath`; `toml`, `yaml` exist too; a non-JSON text
file: `"type": "generic"` and an `x-release-please-version` marker on the version line),
the test command in the PR template. Pin every action by full commit SHA: resolve the tag
with `git ls-remote https://github.com/<org>/<action>.git 'refs/tags/<tag>*'` and take
the peeled `^{}` line when there is one.

**Bootstrapping release-please on an existing repository** (release-please model
only; the CHANGELOG insertion rule is read from release-please 17.6
`src/updaters/changelog.ts`):

- Manifest = the last released version (`{".": "0.1.0"}`); none yet: `0.0.0`.
- `bootstrap-sha` = the default branch head before this change: older, non-conventional
  commits are not parsed. Ignored once a release PR has been merged.
- The next version already announced (e.g. in a version file or a hand-written
  changelog section): `release-as` in the package config for the first release, removed
  after that release PR is merged.
- An existing `CHANGELOG.md` is kept: release-please inserts each new entry right above
  the first line matching `\n###? v?[0-9[]` (`## 1.0`, `### v1.0`, `## [1.0]`). Rename a
  hand-written "unreleased" section so that the generated entry lands above it, and replace the
  format note at the top with "written by release-please, do not edit by hand".
  Exclude `CHANGELOG.md` from the markdown linter (`*` bullets, repeated `### Features`):
  the release PR gets no CI, so the break would first show on the default branch.
- Commits before `bootstrap-sha` are not in the first generated entry nor its GitHub
  release notes: the owner pastes the hand-written items into that release once.
- release-type `simple` bumps `version.txt` only if it exists: the `extra-files` carry the
  real version.

## 3. Repository settings (owner rights, REST)

```sh
R=repos/<owner>/<repo>
gh api -X PATCH $R -F allow_squash_merge=true -F allow_merge_commit=false \
  -F allow_rebase_merge=false -f squash_merge_commit_title=PR_TITLE \
  -f squash_merge_commit_message=BLANK -F delete_branch_on_merge=true
gh api -X PUT $R/actions/permissions/workflow -f default_workflow_permissions=read \
  -F can_approve_pull_request_reviews=true     # lets release-please open its PR
gh api -X PUT $R/private-vulnerability-reporting
```

More, as needed: description, topics (`PUT $R/topics`), secret scanning and push
protection (`PATCH $R` with `security_and_analysis`), alerts (`PUT $R/vulnerability-alerts`),
selected actions (`PUT $R/actions/permissions/selected-actions`: keep the existing
patterns, add the new ones, keep `selected`), the release environment
(`PUT $R/environments/<name>` + `POST …/deployment-branch-policies` with `type=tag`) and
the tag ruleset (`POST $R/rulesets`, `target: tag`, bypass `RepositoryRole` 5 = admin).
Store credentials are set by the owner (`gh secret set <NAME> --env <env>`), never by the
agent. The squash/PR-title and `can_approve_pull_request_reviews` lines above belong to
the release-please model only.

These change a live repository: list them in the proposal, run them only once the owner
approved, then read the settings back (`gh api $R --jq '{allow_squash_merge,…}'`).

## 4. Gotchas

- A run that ended in `startup_failure` cannot be re-run (`403 This workflow run cannot
  be retried`): fix the cause, then dispatch the workflow (`workflow_dispatch`) or push.

To write into the repository's CLAUDE.md (release-please model):

- The release PR is opened with `GITHUB_TOKEN`: **no workflow runs on it**, so required
  checks never report. Dispatch CI on its head branch
  (`gh api -X POST $R/actions/workflows/<ci>.yml/dispatches -f ref=<head branch>`; the CI
  workflow needs `workflow_dispatch:`; that the dispatched run satisfies the ruleset's
  required checks is a hypothesis until the first release PR proves it), or give
  release-please a PAT/App token — a stored secret, so the dispatch is the default.
- The PR-title check does not run on the release PR either: do not make it a required check.
- Publishing to a registry or store (npm, AMO, PyPI) stays the owner's step unless the
  owner asks for an automated publish job.

## Done

The table shows every item `ok` or an owner-accepted deviation; the PR carrying the
files has green CI, its title passing the new check; the settings read back as set.
