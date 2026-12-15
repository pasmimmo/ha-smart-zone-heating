---
name: new-feature
description: >-
  Use this skill whenever starting a new feature, refactor, or bugfix in
  ha-smart-zone-heating on branch develop, including planning, implementation,
  tests, translations, documentation, and local Docker verification.
---

# New Feature & Bugfix Workflow

Follow this checklist for every new feature or non-trivial change on `ha-smart-zone-heating`.

## 1. Pre-Flight Git & Plan Alignment

1. Confirm current branch is `develop` and synced with `origin/develop` (`git fetch origin && git status`). Never commit directly to `main`.
2. For complex or multi-file changes:
   - Check `.dev-tools/TASK_PROGRESS.md` for existing context.
   - Present a short implementation plan/impact outline to the user and get confirmation before large refactors (per `.github/AGENT.md`).
   - Update `.dev-tools/TASK_PROGRESS.md` as work progresses.

3. **Start With Current HA Docs**: Before using unfamiliar or recently changed Home Assistant APIs (platform properties, selectors, `ConfigEntry` lifecycle, Climate/Entity attributes), verify the current `2026.12.2` implementation directly in `developers.home-assistant.io` or inside `szh-dev-test-runner:2026.12.2` rather than assuming older signatures.

## 2. Implementation Checklist

Apply changes cleanly inside `custom_components/smart_zone_heating/`:

- **Config / Data Model**: Update `const.py` and `models.py` (`ZoneRuntimeState`), preserving backward compatibility for older `entry.data` / `entry.options` keys.
- **Core Logic**: Update `coordinator.py`, `generator_lifecycle.py`, `switch_controller.py`, or `notifier.py` while keeping hydraulic valve-before-heater safety ordering intact and cognitive complexity `<= 15` per function.
- **HA Quality Scale Compliance**: Maintain clean entry setup/unload (`async_setup_entry`, `async_unload_entry`), preserve stable `unique_id`s on entities, handle `unavailable` upstream sensors/valves safely with automatic recovery, and keep `ConfigEntry` lifecycle idempotent.
- **No `EntityCategory.CONFIG` Entities**: Add user-facing settings inside `flow_helpers.py` + `config_flow.py` (Setup Wizard and/or 5-section Gear Menu) and wire live refresh in `apply_options_in_place()`. If removing legacy entities, add cleanup to `_cleanup_legacy_entities()` in `__init__.py`.
- **SonarLint Connected Mode (Local IDE)**: `.vscode/settings.json` is bound to `pasmimmo_ha-smart-zone-heating`. Ensure zero Sonar issues (Python & JS cognitive complexity `<= 15`, explicit `void`/`await` on JS promises, `.toSorted` with `localeCompare`, handled `catch (err)`, `_hass` unused param prefix, `< 3%` duplicated lines).
- **Translations & Hassfest**:
  - Update `strings.json`, `translations/it.json`, and `translations/en.json` together.
  - Use `{doc_url}` + `description_placeholders` for all step descriptions (never hardcode URLs in JSON files).
- **Documentation & Changelog**:
  - Update `README.md`, `docs/IT.md`, `docs/EN.md` (with native Mermaid diagrams if states/sequences/flows change, and update `DOC_SECTION_ANCHORS` in `flow_helpers.py` if any linked heading changes).
  - Add an entry in **English** to `CHANGELOG.md`.

## 3. Automated & Live Sandbox Verification

Run all checks after the final edit:

1. Validate JSON syntax and ensure zero literal URLs in `strings.json` and `translations/*.json`.
2. Add or update end-to-end tests in `.dev-tools/tests/` (covering new behavior, edge cases, and legacy migration).
3. Run local lint/test/validation gates:
   - `docker compose -f .dev-tools/docker-compose.test.yml run --rm test-runner`
   - `docker run --rm -v "${PWD}:/workspace" -w /workspace szh-dev-test-runner:2026.12.2 ruff check --config .ruff.toml custom_components/smart_zone_heating`
   - `docker run --rm -v "${PWD}:/github/workspace" -e INPUT_PATH=/github/workspace ghcr.io/home-assistant/hassfest`
4. Verify live behavior when UI/config-flow/runtime entities change:
   - Start or restart `ha-smart-zone-test` (`docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox up -d ha-sandbox` or `docker restart ha-smart-zone-test`), verify `http://localhost:8123` returns HTTP `200`, and inspect `docker logs --tail 50 ha-smart-zone-test` for errors/warnings.

## 4. Commit & Push

- Commit on `develop` with SSH signing active (never `--no-gpg-sign`) and push `git push origin develop`.
