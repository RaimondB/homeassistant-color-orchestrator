# Contributing: development process

This is how a change gets from idea to a release users install through
HACS, and the rules that keep releases working and versions honest. It
applies to people and to AI assistants (see `CLAUDE.md`). Details of the
local CI script and the pre-push checklist are in [docs/CI.md](docs/CI.md).

## 1. Change flow

1. **Branch** from `main`. Never push to `main` directly: every push to
   `main` runs release-please (`release.yml`).
2. **Check locally** before pushing:
   ```sh
   bash scripts/ci                                   # must end with "==> OK"
   python3 scripts/check_floor_semver.py origin/main # if you touched hacs.json or manifest.json
   ```
   `scripts/ci` runs ruff and pytest on the floor environment
   (`requirements_test.txt`, needs Python >= 3.13), plus hassfest and the
   HACS check in Docker. Without Docker or a GitHub token those two are
   skipped with a warning, and only the Validate workflow runs them.
3. **Open a PR** to `main`, then enable auto-merge:
   `gh pr merge <N> --auto --merge --delete-branch`.
   Use a **merge commit**, not squash, so release-please sees every commit
   message (including breaking markers). If you do squash, make the squash
   commit message carry the marker.
4. **CI must pass**:
   | Job (workflow) | What it guarantees |
   |---|---|
   | `test (3.13)` (CI) | Lint, format and tests on the **declared minimum**: `requirements_test.txt` pins the Home Assistant from `hacs.json` (via phacc). |
   | `test (3.14)` (CI) | Tests on the latest Home Assistant. Also re-run weekly on `main`. |
   | `floor-semver` (CI) | A PR that raises the minimum Home Assistant is marked breaking (section 2). A raised manifest requirement floor only warns. |
   | `hassfest` (Validate) | Home Assistant's manifest/integration validation. |
   | `hacs` (Validate) | HACS repository validation. |

   `Test Report-3.13/3.14` are the per-leg test report checks.
5. **Release**: release-please keeps a release PR open on `main` with the
   next version and changelog, computed from the commit messages. Merging
   that PR tags the release and creates the GitHub release. Users then
   update through HACS and restart Home Assistant. release-please pushes
   as `github-actions[bot]`, whose pull-request runs GitHub parks until
   approved, so `release.yml` approves them to give the release PR its
   required checks; no manual commit or approval is needed. The
   release is created as a draft; `release.yml` attaches `<domain>.zip`
   (`scripts/build_release_zip.py`, what the Marketplace installs via
   `hacs.json` `zip_release`) and only then publishes it.

Dependabot PRs follow the same path. This repo has **no auto-merge
workflow**: merge Dependabot PRs by hand once CI is green. Dependabot
ignores the floor pins in `requirements_test.txt` (phacc, pycares): bumping
them would stop testing the minimum.

## 2. Commit messages and versioning

[Semantic Versioning](https://semver.org) driven by
[Conventional Commits](https://www.conventionalcommits.org), as
release-please reads them (`release-please-config.json`, release type
`simple`):

| Commit | Release |
|---|---|
| `fix: ...`, `fix(deps): ...` | patch |
| `feat: ...` | minor |
| `type!: ...` (e.g. `fix!:`, `feat(scope)!:`) **or** a `BREAKING CHANGE: <what users must do>` footer | **major** |
| `docs:`, `ci:`, `build:`, `chore:`, `test:`, `refactor:` | no release |

Both breaking markers work here (unlike the Node-RED repos, whose
semantic-release config only reads the footer). Use the footer anyway when
you can: it ends up in the changelog and tells users what to do.

While the version is `0.x`, a breaking change releases `1.0.0`
(`bump-minor-pre-major` is not set), and after that the major goes up.

Breaking changes include removing or renaming entities or their unique
IDs, select options (modes) or config-entry changes that need user action, and
**raising the minimum Home Assistant version** (section 3).

### Release notes

The changelog and the GitHub release text are what users read in the HACS /
Marketplace update dialog, so they're written for users, not developers.

- Every PR that releases (`fix:`, `feat:`, breaking) carries a
  `BEGIN_COMMIT_OVERRIDE` ... `END_COMMIT_OVERRIDE` block in its description
  (the PR template has one). release-please uses its lines instead of the
  commit messages: one line per entry, starting with the type, saying what
  changes for users and ending with **"No action needed."** or **"Action
  needed: ..."**. The block can still be edited after merging, until the
  release PR merges.
- The override also replaces the merge commit's copy of the PR title, which
  otherwise lists every change twice (merge commits are kept so release-please
  sees each commit; GitHub doesn't allow a blank merge-commit body together
  with the "Merge pull request" title).
- Already published? Edit the release text with
  `gh release edit <tag> --notes-file <file>` and the matching section in
  `CHANGELOG.md`; keep the `## [x.y.z](compare link) (date)` heading.

## 3. Platform support policy

Home Assistant has no LTS: it only supports its latest release. This
integration supports the **Home Assistant releases from about the last 12
months**. The minimum lives in `hacs.json` (`"homeassistant"`); HACS won't
install a release on an older Home Assistant.

Rules:

- **Raise the minimum in a deliberate batch about twice a year**, to the
  release from about 12 months earlier, not on every Home Assistant release.
- **Raising the minimum is a breaking change**: release it as a major
  version, with a `BREAKING CHANGE: Requires Home Assistant <version> or
  later.` footer. The `floor-semver` job fails the PR otherwise. Lowering it
  is not breaking.
- **The declared minimum is the tested minimum.** Change `hacs.json`, the
  phacc pin in `requirements_test.txt` (phacc pins an exact Home Assistant),
  the table in `docs/CI.md` and the README's "Supported Home Assistant
  versions" line together.
- **Python follows the minimum Home Assistant**: the floor leg uses the
  oldest Python that Home Assistant release runs on (`requires-python` and
  the ruff target in `pyproject.toml` match it); the latest leg uses the
  Python the latest Home Assistant needs.
- Raising the code's own needs above the policy minimum (a newer HA API, or
  a library Home Assistant's package constraints only allow from some
  release) is the same thing: raise the minimum, as a major release.

Current minimum: **Home Assistant 2025.12.0** (phacc 0.13.298), Python 3.13.

**Next review: around 2027-06**, when the minimum would move to about
Home Assistant 2026.6.

## 4. Known constraints

- **Flow form serialization**: `tests/test_config_flow.py` serializes forms
  the way the running Home Assistant does (`probatio.to_field_list` from
  2026.x, `voluptuous_serialize.convert` before). A bare callable in a
  schema passes validation but breaks the UI.
- **pycares < 5** in `requirements_test.txt`: Home Assistant 2025.12.0 pins
  aiodns 3.5.0 but not pycares, and pycares 5 breaks that aiodns, so
  aiohttp fails to import. Drop the cap when the minimum Home Assistant pins
  pycares itself.
- **Local Python**: `scripts/ci` needs Python >= 3.13
  (`PYTHON=python3.13 bash scripts/ci`; delete an older `.venv` first, e.g.
  `uv python install 3.13` to get one).
- **Scheduled workflows**: `ci.yml` and `validate.yml` also run weekly.
  GitHub disables a scheduled workflow after 60 days without repository
  activity, which also stops its pull-request runs, so required checks never
  report. Both were disabled this way in 2026-12. If a PR waits on checks
  forever, re-enable them (`gh workflow enable ci.yml`,
  `gh workflow enable validate.yml`).
- Required checks in branch protection must match the CI job names above.
  When the test matrix changes, update branch protection in the same change.
