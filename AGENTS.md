# Smart Zone Heating — Project Instructions (`AGENTS.md`)

> Workspace baseline automatically loaded for every task in `ha-smart-zone-heating`. Extends [`.github/AGENT.md`](.github/AGENT.md) with architecture, domain invariants, tooling, and release standards.
> For multi-step workflows, see `.agents/skills/new-feature/SKILL.md` and `.agents/skills/release-workflow/SKILL.md`.

---

## 1. Project Snapshot & Runtime Baseline

- **Integration**: `smart_zone_heating` ([`manifest.json`](custom_components/smart_zone_heating/manifest.json), HACS-compatible: HACS installs only `custom_components/smart_zone_heating/`).
- **Target Platform**: **Home Assistant `2026.12.2`** / **Python `3.14.10`** (`target-version = "py314"` in [`.ruff.toml`](.ruff.toml)).
- **User Language vs. Repo Language**: Reply to the user in their language (typically Italian). Code comments/docstrings, `CHANGELOG.md`, PR titles/bodies, and GitHub Release notes MUST be in **English**. UI strings must stay aligned across [`strings.json`](custom_components/smart_zone_heating/strings.json), [`it.json`](custom_components/smart_zone_heating/translations/it.json), and [`en.json`](custom_components/smart_zone_heating/translations/en.json).

---

## 2. Architecture & Module Map (`custom_components/smart_zone_heating/`)

| File | Responsibility |
| :--- | :--- |
| `__init__.py` | Entry lifecycle (`async_setup_entry`, `_async_update_listener`, `async_unload_entry`), `PLATFORMS = [CLIMATE, SWITCH, SENSOR, BINARY_SENSOR]`, startup Entity Registry cleanup (`_cleanup_legacy_entities` removes obsolete `number`, `select`, `time`, and legacy switches). |
| `const.py` | Domain constants, `GeneratorPhase` (`StrEnum`), 4-slot defaults (`slot_1`..`slot_4`), cold/hot tolerance defaults (`0.3 °C`, `0.0..2.0 °C`), notification levels (`off`, `debug`, `info`, `warning`, `error`), repeat intervals (`10 min` error / `30 min` warning), legacy key mappings. |
| `models.py` | `ZoneRuntimeState` dataclass + config/time helpers (`read_slot_temp_from_cfg`, `read_slot_enabled_from_cfg`, `parse_time`, `fmt_temp`, `update_from_config`). |
| `coordinator.py` | `SmartZoneHeatingCoordinator(CoordinatorNotificationMixin, CoordinatorSwitchMixin, CoordinatorGeneratorLifecycleMixin)`: thermostat requests, cold/hot tolerances, 4-slot transitions, window monitoring & timers, Watt safety & manual ignition, hydraulic orchestration, in-place option reload (`apply_options_in_place`). |
| `generator_lifecycle.py` | `CoordinatorGeneratorLifecycleMixin`: `GeneratorPhase` state machine (`OFF`, `STARTING`, `RUNNING`, `STOPPING_COOLDOWN`, `MANUAL_OVERRIDE`) and fallback timer cooldown. |
| `switch_controller.py` | `CoordinatorSwitchMixin`: resilient HA switch/climate service calls, startup unavailable-entity grace window, exclusive-control enforcement, and fault tracking. |
| `notifier.py` | `CoordinatorNotificationMixin`: `[SZH]` Logbook + persistent/push notifications (`off < debug < info < warning < error`), active alert tracking, and periodic Error/Warning repeat reminders. |
| `flow_helpers.py` | Shared ConfigFlow/OptionsFlow schemas, selectors, validators, `apply_*_input` helpers, and `DOC_SECTION_ANCHORS` / `build_doc_url()` for Hassfest-compliant doc links. |
| `config_flow.py` | `SmartZoneHeatingConfigFlow` (initial wizard including optional Step 4 notifications) and `SmartZoneHeatingOptionsFlow` (6-section Gear Menu: `general_settings`, `generator_cooldown`, `power_and_safety`, `schedule_slots`, `zones_select` -> `zone_config`, `notifications`). |
| `entity.py` | `SmartZoneBaseEntity` and `SmartZoneEntity` (shared device info, `[SZH]` naming, `Context` tracking). |
| `climate.py` | `SmartZoneThermostat`: uses HA `2026.12.2` native temp properties (`_attr_native_temperature_unit`, `native_current_temperature`, `native_target_temperature`); manual temperature changes set `PRESET_NONE` cleanly without mutating saved preset temperatures. |
| `switch.py` | Device Controls: `[SZH] Impianto Attivo` (`MasterHeatingSwitch`), `[SZH] Fuori Casa` (`GlobalAwaySwitch`), `[SZH] Programmazione Oraria` (`ScheduleEnabledSwitch`). |
| `sensor.py` | Read-only Diagnostics: `SystemStateSensor`, `CooldownRemainingSensor`, `HeaterDiagnosticSensor`, `GeneratorPowerDiagnosticSensor`, `ZoneTempDiagnosticSensor`, `ZoneValveDiagnosticSensor`. |
| `binary_sensor.py` | Read-only Diagnostics: `SystemProblemBinarySensor` and dynamic `ZoneWindowGroupBinarySensor` (hidden via `RegistryEntryHider.INTEGRATION` when a floor has no window sensors configured). |

---

## 3. Non-Negotiable Technical & Domain Invariants

1. **Clean Device Page (No `EntityCategory.CONFIG` Entities)**: All system and per-zone settings live strictly inside the Setup Wizard and the 6-section Gear Menu (`OptionsFlow`), updating live via `apply_options_in_place()` without creating `number`, `select`, or `time` entities.
2. **Hydraulic Safety Ordering**: Always open required zone valves *before* turning on the heat generator; always turn off the heat generator *before* closing valves; never start the generator if all demanding valves are `unavailable`.
3. **Presets vs. Temporary Override**: Saved slot/away preset temperatures (`slot_1`..`slot_4`, `away`) are fixed in configuration; adjusting temperature on the thermostat card applies a temporary override with `preset_mode = PRESET_NONE` until the next slot transition or preset selection.
4. **Window Groups Behavior**: Open window + floor idle -> turn thermostat `OFF` immediately and auto-restore `HEAT` when closed; open window + floor heating -> emit `Warning` and start `window_delay_minutes` countdown before turning `OFF` (cancels if closed early; manual `OFF` during pause never auto-resumes).
5. **Hassfest Translation Rule**: NEVER write literal `http://` or `https://` URLs inside `strings.json` or `translations/*.json`. Always use `{doc_url}` with `description_placeholders={"doc_url": build_doc_url(self.hass, "<section_key>")}` and keep `DOC_SECTION_ANCHORS` in `flow_helpers.py` synchronized with `docs/IT.md` and `docs/EN.md`.
6. **Python Mixin MRO Rule**: In `SmartZoneHeatingCoordinator`, `CoordinatorNotificationMixin` and `CoordinatorSwitchMixin` precede `CoordinatorGeneratorLifecycleMixin`. NEVER add `@property def` stubs raising `NotImplementedError` on earlier mixins—use plain type annotations instead so runtime resolution never shadows the implementing mixin.
7. **SonarCloud & Ruff Quality Gates**:
   - Follow [`.ruff.toml`](.ruff.toml) (`E`, `F`, `W`, `I`, `UP`, `SIM`, `RUF`, max line 120, `E501`/`RUF001` ignored).
   - Keep function **cognitive complexity <= 15** (`python:S3776`), avoid `== 0.0` float equality (`python:S1244`, use `<= 0.0`), avoid nested ternaries (`python:S3358`), avoid unnecessary `async` (`python:S7503`) or `list(...)` (`python:S7504`), and keep new duplicated lines `< 3%`.
8. **Docs & Diagrams**: Update `README.md`, `docs/IT.md`, `docs/EN.md` together using **native Mermaid** diagrams (`flowchart`, `stateDiagram-v2`, `sequenceDiagram`)—do not reintroduce static `.svg` diagram files.

---

## 4. Git, PR & Quality Commands

- **Branching & Signing**: Work strictly on `develop` (never commit/push directly to `main`). SSH commit signing is enabled—never use `--no-gpg-sign`.
- **PR Policy**: Promote changes only via PR `develop -> main`. **NEVER** run `gh pr merge` or approve PRs yourself unless explicitly asked after review; open/update the PR, verify all checks pass, and let the user review and merge.
- **Documentation & Tracking**: Maintain `.dev-tools/TASK_PROGRESS.md` on multi-step work. Write `CHANGELOG.md`, PR summaries, and Release Notes in **English**.

```powershell
# 1. Full local quality gate (Python 3.14.10 / HA 2026.12.2): compile + Ruff E/F/W + 26+ pytest scenarios
docker compose -f .dev-tools/docker-compose.test.yml run --rm test-runner

# 2. Strict Ruff check matching GitHub Super-Linter (.ruff.toml)
docker run --rm -v "${PWD}:/workspace" -w /workspace szh-dev-test-runner:2026.12.2 ruff check --config .ruff.toml custom_components/smart_zone_heating

# 3. Live Home Assistant 2026.12.2 sandbox (http://localhost:8123)
docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox up -d ha-sandbox
docker restart ha-smart-zone-test   # after edits in custom_components/smart_zone_heating/
docker stop ha-smart-zone-test      # when finished
```
