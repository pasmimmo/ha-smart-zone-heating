# Smart Zone Heating — Project Instructions (`AGENTS.md`)

> Workspace baseline automatically loaded for every task in `ha-smart-zone-heating`. Extends [`.github/AGENT.md`](.github/AGENT.md) with architecture, domain invariants, tooling, and release standards.
> For multi-step workflows, see `.agents/skills/new-feature/SKILL.md` and `.agents/skills/release-workflow/SKILL.md`.

---

## 1. Project Snapshot & Runtime Baseline

- **Integration**: `smart_zone_heating` ([`manifest.json`](custom_components/smart_zone_heating/manifest.json), HACS-compatible: HACS installs only `custom_components/smart_zone_heating/`).
- **Target Platform**: **Home Assistant `>= 2026.12.2`** ([`hacs.json`](hacs.json)) / **Python `3.14.10`** (`target-version = "py314"` in [`.ruff.toml`](.ruff.toml)).
- **User Language vs. Repo Language**: Reply to the user in their language (typically Italian). Code comments/docstrings, `CHANGELOG.md`, PR titles/bodies, and GitHub Release notes MUST be in **English**. [`strings.json`](custom_components/smart_zone_heating/strings.json) is the canonical English source aligned with [`en.json`](custom_components/smart_zone_heating/translations/en.json) and [`it.json`](custom_components/smart_zone_heating/translations/it.json).

---

## 2. Architecture & Module Map (`custom_components/smart_zone_heating/`)

| File | Responsibility |
| :--- | :--- |
| `__init__.py` | Entry lifecycle (`async_migrate_entry`, `async_setup_entry`, `_async_update_listener`, `async_unload_entry`), `SmartZoneConfigEntry` (`entry.runtime_data`), `PLATFORMS = [CLIMATE, SWITCH, SENSOR, BINARY_SENSOR]`, and static JS & sidebar panel setup (`_async_ensure_frontend_registered`). |
| `migration.py` | Isolated `v1.x/v2.0 -> v2.1.0` `ConfigEntry` upgrade normalization (`migrate_v1_to_v2_data`, `migrate_v2_to_v3_data`), `LEGACY_PRESET_ALIASES` for `RestoreEntity` compatibility, and obsolete entity registry purge (`cleanup_legacy_entities`). |
| `const.py` | Domain constants, `GeneratorPhase` (`StrEnum`), global dynamic preset bounds/palette (`MIN_PRESETS..MAX_PRESETS`, `PRESET_COLOR_PALETTE`), 7×48 weekly grid constants (`WEEKDAYS`, `WEEKLY_SLOTS_PER_DAY`, `WEEKLY_PRESET_OFF`), and tolerance/notification/lookahead defaults. |
| `models.py` | `ZoneRuntimeState` dataclass + global preset normalization, `build_default_weekly_schedule`, `remap_invalid_presets_to_off`, `should_start_heating`, `resolve_lookahead_next_hour`, `should_skip_by_lookahead`, and `slot_index_for_datetime`. |
| `coordinator.py` | `SmartZoneHeatingCoordinator` (`SmartZoneConfigEntry` owner): composes `self.notifier`, `self.switches`, `self.lifecycle`; orchestrates tolerances, 2-pass 1h Gestione Anticipata (`lookahead_enabled`, bypassed when stove active for another floor), global presets + weekly transitions, windows, Watt safety, hydraulics, `sync_unavailable_repair_issue`, and live updates (`apply_options_in_place`, `async_set_zone_weekly_schedule`). |
| `generator_lifecycle.py` | `GeneratorLifecycleManager` + `GeneratorLifecycleHostProtocol`: `GeneratorPhase` state machine (`OFF`, `STARTING`, `RUNNING`, `STOPPING_COOLDOWN`, `MANUAL_OVERRIDE`) and fallback timer cooldown. |
| `switch_controller.py` | `SwitchController` + `SwitchControllerHostProtocol`: resilient HA switch calls, Wi-Fi latency grace, exclusive-control enforcement, and registry visibility management. |
| `notifier.py` | `NotificationManager` + `NotificationHostProtocol`: `[SZH]` Logbook + persistent/push notifications (`off < debug < info < warning < error`), active alert tracking, and periodic Error/Warning repeat reminders. |
| `websocket_api.py` | HA WebSocket commands (`smart_zone_heating/get_schedule`, `set_schedule`, `set_schedule_enabled`) using `hass.config_entries.async_loaded_entries(DOMAIN)`, `entry.runtime_data`, and live Overview telemetry (`entity_ids`, `tracked_entity_ids`, `window_timer_minutes_left`). |
| `frontend/szh-schedule-card.js` | Zero-build ES module Web Component rendering the dual-tab sidebar `<szh-schedule-panel>` (`Overview` + 7×48 `Weekly Schedule`), `<szh-overview-view>`, and Lovelace `<szh-schedule-card>` (XSS-safe DOM, IT/EN UI). |
| `diagnostics.py` | Native HA Diagnostics (`async_get_config_entry_diagnostics` + `async_redact_data`). |
| `repairs.py` | Native HA Repairs (`sync_unavailable_repair_issue` via `issue_registry`). |
| `flow_helpers.py` | Shared schemas, selectors, validators, dynamic zone add/remove helpers (`build_unique_zone_id`, `remove_zone_entities`), and `DOC_SECTION_ANCHORS` / `build_doc_url()`. |
| `config_flow.py` | `SmartZoneHeatingConfigFlow` (`VERSION = 3`, Wizard with global `preset_count` 1..10 + Step 1b presets + simplified Step 2 zones + Step 4 notifications) and `SmartZoneHeatingOptionsFlow` (native `self.config_entry`, 5-section thematic Gear Menu: `general_settings` -> `system_settings`/`presets_select`, `zones_select`, `generator_power`, `plant_safety`, `notifications` + dynamic preset/zone add & remove). |
| `entity.py` | `SmartZoneBaseEntity` and `SmartZoneEntity` (shared `DeviceInfo`, `_attr_has_entity_name = True`, `Context` tracking). |
| `climate.py` | `SmartZoneThermostat` (`PARALLEL_UPDATES = 0`, `_attr_translation_key`, `translation_placeholders`): HA `2026.12.2` native temp properties + temporary `PRESET_NONE` override. |
| `switch.py` | Device Controls (`PARALLEL_UPDATES = 0`, `_attr_translation_key`): `MasterHeatingSwitch`, `GlobalAwaySwitch`, `ScheduleEnabledSwitch`. |
| `sensor.py` | Read-only Diagnostics (`PARALLEL_UPDATES = 0`, `_attr_translation_key`, `SensorDeviceClass.ENUM` on heater/valve): `SystemStateSensor`, `CooldownRemainingSensor`, `HeaterDiagnosticSensor`, `GeneratorPowerDiagnosticSensor`, `ZoneTempDiagnosticSensor`, `ZoneValveDiagnosticSensor`. |
| `binary_sensor.py` | Read-only Diagnostics (`PARALLEL_UPDATES = 0`, `_attr_translation_key`): `SystemProblemBinarySensor` and dynamic `ZoneWindowGroupBinarySensor`. |

---

## 3. Non-Negotiable Technical & Domain Invariants

1. **Clean Device Page (No `EntityCategory.CONFIG` Entities)**: All system and per-zone settings live strictly inside the Setup Wizard and the 5-section thematic Gear Menu (`OptionsFlow`), updating live via `apply_options_in_place()` without creating `number`, `select`, or `time` entities. Weekly timetables live in the sidebar panel (`<szh-schedule-panel>`), while Section 1 (`general_settings`) houses a clean submenu (`system_settings` for `temp_away`/tolerances/`lookahead_enabled` + `presets_select` for dynamic `1..10` global presets whose removal auto-remaps weekly cells to `off`), and Section 4 (`plant_safety`) owns cooldown, manual ignition safety, and `exclusive_control`.
2. **Hydraulic Safety Ordering**: Always open required zone valves *before* turning on the heat generator; always turn off the heat generator *before* closing valves; never start the generator if all demanding valves are `unavailable`.
3. **Presets vs. Temporary Override**: Saved global preset temperatures (`preset_1`..`preset_N`) and global `away` setpoint are fixed in configuration; adjusting temperature on the thermostat card applies a temporary override with `preset_mode = PRESET_NONE` until the next scheduled block change or preset selection (manual `PRESET_NONE` also bypasses 1-hour Gestione Anticipata).
4. **Window Groups Behavior**: Open window + floor idle -> turn thermostat `OFF` immediately and auto-restore `HEAT` when closed; open window + floor heating -> emit `Warning` and start `window_delay_minutes` countdown before turning `OFF` (cancels if closed early; manual `OFF` during pause never auto-resumes).
5. **Hassfest Translation Rule**: NEVER write literal `http://` or `https://` URLs inside `strings.json` or `translations/*.json`. Always use `{doc_url}` with `description_placeholders={"doc_url": build_doc_url(self.hass, "<section_key>")}` and keep `DOC_SECTION_ANCHORS` in `flow_helpers.py` synchronized with `docs/IT.md` and `docs/EN.md`.
6. **Collaborator Composition Rule (No Stubs or Runtime MRO)**: `SmartZoneHeatingCoordinator` uses explicit composition (`self.notifier`, `self.switches`, `self.lifecycle`) backed by `typing.Protocol` contracts (`NotificationHostProtocol`, `SwitchControllerHostProtocol`, `GeneratorLifecycleHostProtocol`). Keep state fields on the coordinator and NEVER reintroduce multiple inheritance or runtime `NotImplementedError` stubs. Also keep frontend JS DOM construction XSS-safe (`createElement` + `textContent`, never `innerHTML`).
7. **SonarCloud, SonarLint & Ruff Quality Gates**:
   - Local VS Code **SonarLint Connected Mode** is bound via [`.vscode/settings.json`](.vscode/settings.json) (`pasmimmo_ha-smart-zone-heating`) so issues surface locally before pushing.
   - CI runs pytest + XML coverage (`coverage.xml`) and uploads to SonarCloud via `.github/workflows/sonar.yml` + `sonar-project.properties` (`python:S7503` scoped strictly to HA Core's 6 required `async` entry points).
   - Follow [`.ruff.toml`](.ruff.toml) (`E`, `F`, `W`, `I`, `UP`, `SIM`, `RUF`, max line 120, `E501`/`RUF001` ignored) and keep extended Ruff (`B, C90, ASYNC, PIE, PT, RET, PERF, PL, RUF`) clean with zero `# NOSONAR`.
   - Keep function **cognitive complexity <= 15** (`python:S3776` & `javascript:S3776`), avoid `== 0.0` float equality (`python:S1244`, use `<= 0.0`), avoid nested ternaries (`python:S3358` & `javascript:S3358`), avoid unnecessary `async` (`python:S7503`) or `list(...)` (`python:S7504`), rename unused framework callback args (`_hass`, `python:S1172`), handle JS promises explicitly (`void` / `await`, `javascript:S9383`), use `.toSorted((a, b) => a.localeCompare(b))` (`javascript:S4043` / `S2871`), handle `catch (err)` cleanly (`javascript:S2486`), and keep new duplicated lines `< 3%`.
8. **Docs & Diagrams**: Update `README.md`, `docs/IT.md`, `docs/EN.md` together using **native Mermaid** diagrams (`flowchart`, `stateDiagram-v2`, `sequenceDiagram`)—do not reintroduce static `.svg` diagram files.

---

## 4. Git, PR & Quality Commands

- **Branching & Signing**: Work strictly on `develop` (never commit/push directly to `main`). SSH commit signing is enabled—never use `--no-gpg-sign`.
- **PR Policy**: Promote changes only via PR `develop -> main`. **NEVER** run `gh pr merge` or approve PRs yourself unless explicitly asked after review; open/update the PR, verify all checks pass, and let the user review and merge.
- **Documentation & Tracking**: Maintain `.dev-tools/TASK_PROGRESS.md` on multi-step work. Write `CHANGELOG.md`, PR summaries, and Release Notes in **English**.

```powershell
# 1. Full local quality gate (Python 3.14.10 / HA 2026.12.2): compile + Ruff E/F/W + pytest scenarios + coverage
docker compose -f .dev-tools/docker-compose.test.yml run --rm test-runner

# 2. Strict Ruff check matching GitHub Super-Linter (.ruff.toml)
docker run --rm -v "${PWD}:/workspace" -w /workspace szh-dev-test-runner:2026.12.2 ruff check --config .ruff.toml custom_components/smart_zone_heating

# 3. Live Home Assistant 2026.12.2 sandbox (http://localhost:8123)
docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox up -d ha-sandbox
docker restart ha-smart-zone-test   # after edits in custom_components/smart_zone_heating/
docker stop ha-smart-zone-test      # when finished
```
