## Description

Briefly describe the changes introduced by this Pull Request.

## Target Scope

- [ ] Coordinator / Lifecycle / Safety logic (`custom_components/smart_zone_heating/`)
- [ ] Config / Options Flow & Migration
- [ ] Frontend Schedule Panel & Overview Card (`frontend/szh-schedule-card.js`)
- [ ] Translations, Documentation (`README.md`, `docs/`) & CI

## Checklist & Verification

- [ ] `docker compose -f .dev-tools/docker-compose.test.yml run --rm test-runner` passes all tests
- [ ] `ruff check --config .ruff.toml custom_components/smart_zone_heating` passes with 0 warnings/errors
- [ ] `strings.json`, `translations/en.json`, and `translations/it.json` are aligned with zero hardcoded URLs (Hassfest-ready)
- [ ] Bilingual documentation (`README.md`, `docs/EN.md`, `docs/IT.md`) and `CHANGELOG.md` updated where applicable
- [ ] No real secrets, tokens, or Home Assistant private entities are included in the commit
