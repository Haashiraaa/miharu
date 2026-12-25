# Releasing

Changelog, version numbers and tags are automated, with release-please. You never edit
`CHANGELOG.md`, bump a version or run `git tag` by hand. What drives it all is the **commit
message** (in practice the pull request title, since pull requests are squash-merged).

## How it works

Releases happen **only from `main`**.

1. Work is merged into `main` with a squash merge. The pull request title follows
   [Conventional Commits](https://www.conventionalcommits.org/): `feat: ...`, `fix: ...`,
   `chore: ...`. That title becomes the commit message on `main`.
2. On every push to `main`, the **Release** workflow (`.github/workflows/release.yml`) runs
   [release-please](https://github.com/googleapis/release-please). It reads the commits since
   the last release and keeps one pull request open, titled `chore(main): release X.Y.Z`.
3. That pull request only holds the new `CHANGELOG.md` section and the version bump
   (`pyproject.toml`, `.release-please-manifest.json`).
4. **A person merges that pull request when they want to ship.** Merging creates the tag
   `vX.Y.Z` and a GitHub Release with the same notes, and then the same workflow builds the
   package and publishes it to [PyPI](https://pypi.org/project/miharu/). Until then nothing is
   tagged or published. A version on PyPI can never be replaced, only followed by a newer one.
5. Servers install a tag, not a branch tip.

## What each commit type does

| Commit type | Appears in changelog | Version effect (before 1.0) |
|---|---|---|
| `feat:` | Features | minor bump (0.1.0 → 0.2.0) |
| `fix:`, `perf:` | Bug fixes, Performance | patch bump (0.1.0 → 0.1.1) |
| `refactor:`, `docs:` | Refactoring, Documentation | no release on their own |
| `test:`, `chore:`, `ci:`, `build:`, `style:` | hidden | no release on their own |
| `feat!:` or a `BREAKING CHANGE:` footer | Features, flagged | minor bump before 1.0, major after |

A scope is optional: `feat(notifiers): add Discord`. The **Commit messages (advisory)** CI job
warns about any commit on a branch that is not in this form. It never fails the build.

## One-time setup (in GitHub, not in code)

1. **Allow Actions to open pull requests:** Settings → Actions → General → Workflow permissions →
   tick "Allow GitHub Actions to create and approve pull requests".
2. **Or create a token instead** (then step 1 is not needed): a fine-grained personal access token
   for this repository only, with *Contents: read and write* and *Pull requests: read and write*,
   saved as a repository secret named exactly `RELEASE_PLEASE_TOKEN`.
3. **Protect `main`:** Settings → Rules → Rulesets (or Branches) → target `main`: require a pull
   request, and block force pushes and deletion. If you also require the status check **`ci-ok`**,
   let yourself bypass the rule: CI skips release pull requests on purpose (see below), so the
   check never appears on them.

4. **Let the workflow publish to PyPI** (trusted publishing, so there is no token to keep): on
   PyPI, signed in, open [Publishing](https://pypi.org/manage/account/publishing/) and add a
   pending publisher for GitHub with project name `miharu`, owner `Haashiraaa`, repository
   `miharu`, workflow `release.yml` and environment `pypi`. Until this is done, the publish job
   fails and the rest of the release still works.

## First release

`release-please-config.json` has a `bootstrap-sha`, the commit from which history is counted, and
`.release-please-manifest.json` says the current version is `0.1.0`, matching the baseline
section in `CHANGELOG.md`. The first release pull request will propose `0.2.0` if a `feat:` has
been merged since, or `0.1.1` for a `fix:`.

## CI and releases

CI (`.github/workflows/ci.yml`) does not run on the release pull request or the release commit:
they only change version numbers and the changelog, and the code was already tested on its own
branch and on `main`. So check that `main` is green before merging a release pull request.

## If something goes wrong

- **The release pull request has a wrong version:** edit its branch, or set `"release-as"` in
  `release-please-config.json` in a commit with a visible type, then remove it after the release.
- **A pull request was squash-merged with a non-conventional title:** edit the merged pull
  request's description, add the block below, then merge anything small into `main` so
  release-please runs again:

  ```
  BEGIN_COMMIT_OVERRIDE
  feat(notifiers): add Discord alerts
  END_COMMIT_OVERRIDE
  ```
- **The publish job failed:** fix the cause (usually step 4 above), then open the run in the
  Actions tab and press "Re-run failed jobs".
- **The Release workflow fails with a permissions error:** setup step 1 or 2 was missed.
