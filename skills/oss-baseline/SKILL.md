---
name: oss-baseline
description: "Audit an open-source repository against the owner's baseline (CI with pinned actions, secret scan, OpenSSF Scorecard, Dependabot, SECURITY/CONTRIBUTING, issue forms and PR template, Conventional Commit PR titles, squash merge, release-please) and add what is missing from the templates. Trigger on « audit open source », « mets ce repo aux standards », « prépare la publication », a new public repository, or /oss-baseline."
---

# OSS baseline

Reference implementation: `slecorvec/firefox-gotify`. Templates sit next to this file in
`templates/`, at the path they take in a repository.

## 1. Audit

Read the repository (files, `git log`, and over REST with the owner's rights:
`gh api repos/<owner>/<repo>` for the merge settings, `…/rulesets`,
`…/private-vulnerability-reporting`). One row per item, status `ok` / `missing` /
`deviates (how)`:

| Item | Baseline |
| --- | --- |
| License | `LICENSE` file, SPDX id in the package manifest if any |
| README | what it does, install, usage, how to run the tests, badges (CI, Scorecard) |
| `SECURITY.md` | private reporting through GitHub, supported versions, scope; reporting enabled |
| `CONTRIBUTING.md` | project rules, how to test, Conventional Commit PR titles |
| Issue forms, PR template | `templates/.github/ISSUE_TEMPLATE/`, `templates/.github/pull_request_template.md` |
| CI on pull requests | lint + tests + secret scan over the full history (gitleaks); workflow hardening of claude-conf `rules/git.md` |
| Scorecard | `ossf/scorecard-action`, `publish_results: true`, README badge |
| Dependabot | every ecosystem in the repo (github-actions included), `commit-message: {prefix: chore, include: scope}` so its titles pass the PR-title check |
| PR title check | `templates/.github/workflows/pr-title.yml` |
| Releases | `templates/.github/workflows/release-please.yml`, `release-please-config.json`, `.release-please-manifest.json`; `CHANGELOG.md` written by release-please |
| Merge settings | squash only, title = PR title (step 3) |
| Ruleset on the default branch | PR required, required status checks = the CI jobs, no force-push, no deletion |
| Claude config | `CLAUDE.md` with layout, test command, done criterion; repository-specific only (the generic part is claude-conf) |

Report the table, then the list of changes you propose, cheapest first. A repository whose
default branch is force-pushed by a mirror gets no ruleset there: say so, do not add one.

## 2. Add files (on approval)

Copy each missing template, then adapt it: placeholders `<owner>/<repo>`, the version file
in `extra-files` (`"type": "json"` + `jsonpath`; `toml`, `yaml` exist too; a non-JSON text
file: `"type": "generic"` and an `x-release-please-version` marker on the version line),
the test command in the PR template. Pin every action by full commit SHA: resolve the tag
with `git ls-remote https://github.com/<org>/<action>.git 'refs/tags/<tag>*'` and take
the peeled `^{}` line when there is one.

**Bootstrapping release-please on an existing repository** (first applied on
firefox-gotify; the CHANGELOG insertion rule is read from release-please 17.6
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

These change a live repository: list them in the proposal, run them only once the owner
approved, then read the settings back (`gh api $R --jq '{allow_squash_merge,…}'`).

## 4. Gotchas to write into the repository's CLAUDE.md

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
