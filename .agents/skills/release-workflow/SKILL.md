---
name: release-workflow
description: >-
  Use this skill when preparing, validating, opening a PR for, or publishing a
  new version release of ha-smart-zone-heating (e.g., v1.2.x or v1.3.0),
  including CI/SonarCloud verification, GitHub Release creation, and post-merge
  develop synchronization.
---

# Release Workflow (`develop` -> `main` -> GitHub Release)

Execute this sequence carefully for every release.

## 1. Read-Only Reconnaissance from Last Tag

1. Fetch remote refs/tags and confirm the working tree is clean on `develop` (`git fetch origin --tags && git status`).
2. Identify the latest Git tag (`$lastTag = git describe --tags --abbrev=0 origin/main`) and inspect every commit and merged PR since that tag (`git log "$lastTag..HEAD" --oneline` and `gh pr list --state merged --limit 20`).
3. Classify the **SemVer** bump based on actual scope since `$lastTag` (`MAJOR` breaking changes / `MINOR` backward-compatible features / `PATCH` fixes & maintenance) and ensure every notable change is captured.

## 2. Prepare Release on `develop`

1. Bump `"version"` in `custom_components/smart_zone_heating/manifest.json` to match the decided SemVer (`X.Y.Z`).
2. Finalize `CHANGELOG.md` with section `## [X.Y.Z] - YYYY-MM-DD` written in **English** (*Keep a Changelog*: `Added` / `Changed` / `Fixed`).
3. Verify `README.md`, `docs/IT.md`, `docs/EN.md`, `.dev-tools/TASK_PROGRESS.md`, `strings.json`, and `translations/*.json` match the release behavior and section anchors in `flow_helpers.py`.
4. Verify no literal `http(s)://` URL exists in `strings.json` or `translations/*.json` (Hassfest requirement).

## 3. Final Pre-PR Quality Gates

Run all local checks after the final edit:

```powershell
docker compose -f .dev-tools/docker-compose.test.yml run --rm test-runner
docker run --rm -v "${PWD}:/workspace" -w /workspace szh-dev-test-runner:2026.12.2 ruff check --config .ruff.toml custom_components/smart_zone_heating
docker run --rm -v "${PWD}:/github/workspace" -e INPUT_PATH=/github/workspace ghcr.io/home-assistant/hassfest
```

Check local VS Code SonarLint (Connected Mode bound via `.vscode/settings.json` to `pasmimmo_ha-smart-zone-heating`) plus JSON validity on `manifest.json`, `hacs.json`, `strings.json`, and `translations/*.json`, commit with SSH signing, and `git push origin develop`.

## 4. Open PR & Verify All CI / SonarCloud Gates

1. Open PR targeting `main` from `develop` (`gh pr create --base main --head develop ...`) using the checklist from `.github/PULL_REQUEST_TEMPLATE.md` and an **English** changelog summary.
2. Wait for all checks (`gh pr checks <PR>`) to complete with `pass`:
   - `Hassfest Validation`
   - `HACS Validation`
   - `Code Quality (Ruff & Syntax)`
   - `Super-Linter` (`GITHUB_ACTIONS`, `GITLEAKS`, `JSON`, `PYTHON_RUFF`)
   - `CodeQL` / `Analyze (actions)` / `Analyze (python)`
   - `SonarCloud Code Analysis` (`status: OK`, `0` unresolved issues — inspect exact issues via `https://sonarcloud.io/api/issues/search?componentKeys=pasmimmo_ha-smart-zone-heating&pullRequest=<PR>&resolved=false` if failing)
3. **STOP** and report status to the user. NEVER run `gh pr merge` or approve the PR yourself.

## 5. Post-Merge Release & Sync (After User Merges PR)

Once the user confirms the PR is merged into `main`:

1. Fetch remote state (`git fetch origin`) and confirm `Validate`, `GitHub Super-Linter`, and `CodeQL` completed `success` on `main`.
2. Verify tag `vX.Y.Z` does not already exist (`git ls-remote --tags origin refs/tags/vX.Y.Z`). Never overwrite existing tags.
3. Publish the GitHub Release targeting the `main` merge commit with **English** release notes (derived from `CHANGELOG.md` + `Full Changelog` compare link):
   ```powershell
   gh release create vX.Y.Z --target <main_merge_sha> --title "vX.Y.Z - <Concise Release Title>" --notes-file <english_notes_file>
   ```
4. Align `develop` and local `main` with the GitHub merge commit so neither branch drifts behind:
   ```powershell
   git fetch origin --tags
   git fetch origin main:main
   git merge --ff-only origin/main
   git push origin develop
   ```
5. Stop the local sandbox container if no longer needed (`docker stop ha-smart-zone-test`).
