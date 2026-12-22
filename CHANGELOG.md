# Changelog

All notable changes to **Smart Zone Heating** are documented in this file.

## [Unreleased]

## [2.2.1] - 2026-12-22

### Added
- **Timed Manual Setpoint Override (`manual_override_minutes`) & Per-Zone Diagnostic Counter (`const.py`, `models.py`, `coordinator.py`, `climate.py`, `sensor.py`, `config_flow.py`, `flow_helpers.py`, `websocket_api.py`, `szh-schedule-card.js`)**:
  - Manual temperature adjustments (`PRESET_NONE`) now default to a fixed **`180 min` (3-hour)** duration configurable in Gear Menu Section 1a (`system_settings`, `0..720 min`; `0` restores classic next-block behavior).
  - While timed override is active, schedule transitions do not prematurely cancel it; once the timer expires, each zone automatically returns to the currently scheduled preset (or `Away` / previous preset if schedule is disabled) and logs an `Info` event.
  - Added per-zone read-only diagnostic counter sensor **`ZoneOverrideRemainingSensor`** (`[SZH] Manual Override Timer <Zone>`, `UnitOfTime.MINUTES`, `EntityCategory.DIAGNOSTIC`), restart persistence via `RestoreEntity`, WebSocket telemetry, and `Overview` countdown badge.

### Fixed
- **Unified Watt-Driven Safety Valve Countdown & Post-Purge False Alert Fix (`generator_lifecycle.py`, `coordinator.py`, `sensor.py`)**:
  - With Watt monitoring enabled, `cooldown_minutes` now starts **when electrical power drops below `power_threshold_watt`** (after `power_grace_seconds`) and **resets** if power climbs back above threshold (e.g. post-shutdown stove fan/cleaning purges), closing the safety valve only after the full continuous below-threshold countdown (or starting immediately at shutdown when no Watt sensor is configured / offline).
  - Persisted active cooldown state (`in_cooldown`, `cooldown_started_at`, `cooldown_until`, `cooldown_zone_id`) on `HeaterDiagnosticSensor` (`RestoreEntity`) so integration reloads or Home Assistant restarts mid-cooldown do not falsely trigger `Manual Override`.
- **Transient Temperature Sensor Glitch Resilience (`coordinator.py`, `models.py`)**:
  - Preserves the last valid room temperature across brief `unavailable` sensor glitches shorter than `TEMP_SENSOR_UNAVAILABLE_GRACE_SECONDS` (`5 s`) before clearing `requesting_heat`, eliminating sub-second generator OFF/ON bounces while keeping Repairs/Error detection unchanged.

## [2.2.0] - 2026-12-15

### Added
- **Companion App Notification Channels & Platform-Aware Priorities (`notifier.py`, `coordinator.py`, `generator_lifecycle.py`)**:
  - Automatically detects `notify.mobile_app_*` targets (identifying Android vs. Apple iOS via `mobile_app` config entries / device registry, with safe cross-platform fallback) while keeping non-mobile targets (`persistent_notification`, etc.) clean without mobile-only `data` keys.
  - **First `Error` alert (`🚨`)**: delivered on `SZH Error` (`importance: high`, `priority: high`, `ttl: 0` on Android; `push.interruption-level: time-sensitive` on iOS) with `tag: "szh-error"`.
  - **Repeated `Error` reminders & `Recovery` (`✅`)**: downgraded to `Info` delivery settings (`SZH Info`, `importance: default`, iOS `active`) using separate non-colliding replacement tags (`szh-error-reminder`, `szh-recovery`).
  - **`Warning` (`⚠️`) & `Info` (`ℹ️`)**: follow platform default delivery (`SZH Warning` / `SZH Info`, `importance: default`, iOS `active`), with per-condition replacement tags (`szh-window-<zone_id>`, `szh-manual-safety`, `szh-cooldown-fallback`) on persistent Warning reminders.
  - **`Debug` (`🔧`)**: always silent (`SZH Debug`, `importance: min` on Android; `push.interruption-level: passive` on iOS).
  - Groups all Companion App alerts under `group: "smart-zone-heating"`.

## [2.1.0] - 2026-12-15

### Added
- **Global Dynamic Presets (`1..10`) (`const.py`, `models.py`, `coordinator.py`, `config_flow.py`, `websocket_api.py`, Frontend)**:
  - Replaced fixed 4 per-zone schedule slots (`slot_1..4`) with **1 to 10 globally shared Presets** (`preset_id`, `name`, `temp`) and a shared global **Away** setpoint (`temp_away`).
  - Added Setup Wizard Step 1 `preset_count` (`1..10`) + Step 1b (`async_step_preset`) and simplified Step 2 (`async_step_zone`) without redundant per-floor preset temperatures.
  - Added Gear Menu Section 1 submenu (`general_settings` -> `system_settings` + `presets_select`) supporting live preset editing (`preset_config`), dynamic creation up to 10 (`preset_add`), and removal down to 1 (`preset_remove`) with automatic calendar cell cleanup to `off`.
  - Updated WebSocket payload (`presets`, `temp_away`) with dynamic 10-color palette styling and updated `<szh-schedule-editor>` / `<szh-overview-view>` to render dynamic global presets cleanly without `"fasce"` terminology.
- **Automatic ConfigEntry Migration (`VERSION = 3`) (`migration.py`, `__init__.py`)**:
  - Automatically converts `v1.x` and `v2.0.x` configs into `v2.1.0` global presets (`1..10`), preserving distinct per-floor slot temperatures as separate labeled global presets when needed and synthesizing explicit `7×48` weekly timetables.
- **CI Test Coverage & SonarCloud CI-Based Analysis (`sonar.yml`, `sonar-project.properties`)**:
  - Added `.github/workflows/sonar.yml` executing the full `pytest` suite (`Python 3.14.10` / `pytest-homeassistant==2026.12.2`) with `pytest-cov` (`coverage.xml`) on every `develop`/`main` push and Pull Request before uploading coverage and analysis to SonarCloud.
  - Added `pytest-cov` into `.dev-tools/Dockerfile.test` and `.dev-tools/docker-compose.test.yml` so local `test-runner` runs display per-module coverage metrics directly.
  - Replaced `.sonarcloud.properties` with `sonar-project.properties` configured for `sonar.python.coverage.reportPaths=coverage.xml`, `sonar.coverage.exclusions=custom_components/smart_zone_heating/frontend/**` (keeping JS static/XSS analysis active while measuring Python backend test coverage cleanly), and targeted `python:S7503` exclusions for the 6 mandatory Home Assistant Core async entry points.

### Fixed
- **Coordinator Reload After Active Preset Removal (`coordinator.py`)**:
  - Initialized `_listeners`, `_unsub_*`, `_unsub_window_timers`, `_evaluating`, and `_eval_pending` before `_init_zones()` in `SmartZoneHeatingCoordinator.__init__`, preventing an `AttributeError` on startup/reload when deleting a preset assigned to the current weekly slot remaps that slot to `off`.

## [2.0.0] - 2026-12-15

### ⚠️ Breaking / Requirements
- **Minimum Home Assistant Version Raised to `2026.12.2`**: Updated `hacs.json` and integration architecture to require Home Assistant `2026.12.2+` (Python `3.14.10`), leveraging `ConfigEntry.runtime_data`, `OptionsFlow` native `self.config_entry`, `StaticPathConfig`, `async_migrate_entry` (`VERSION = 2`), and entity `translation_placeholders`.

### Added
- **Seamless Automatic Upgrade Migration (`v1.x` -> `v2.0.0`) (`migration.py`, `VERSION = 2`)**:
  - Added native Home Assistant `async_migrate_entry` (`VERSION = 2`) automatically converting `v1.0.x`, `v1.1.x`, and `v1.2.x` config entries (`hysteresis`, `day`/`night`/`morning`/`afternoon`/`evening` slot temps, times, and enable flags, plus any pre-v2 `smart_management_enabled`) into clean canonical `v2.0` keys without data loss.
  - Preserved legacy preset alias fallback (`day`, `giorno`, `morning`, `mattina`, etc.) in `resolve_preset_key` so restored thermostat states after reboot map seamlessly onto `slot_1..4`, and restored one-time legacy `number`/`select`/`time`/`switch` Entity Registry cleanup during v1->v2 migration.
- **Dual-Tab Sidebar Panel (`Overview` + `Weekly Schedule`) & Lovelace Card**:
  - Added `custom_components/smart_zone_heating/frontend/szh-schedule-card.js` (zero-build ES module Web Component) registered automatically as the **Smart Zone Heating** sidebar panel (`Overview` default tab + `Schedule` tab) and auto-loaded Lovelace card (`custom:szh-schedule-card`, with optional `view: "overview"`).
  - **Live Overview Tab**: displays system status banner (`GeneratorPhase`, live Watt draw, dissipation timer, sensor/device alerts), interactive master/away/schedule toggles, and per-floor cards with live room/target temps, `+/- 0.5°C` step controls, preset pills, `HEAT/OFF` toggle, valve/window status, and one-click jump to edit that floor's weekly schedule.
  - **Weekly Schedule Tab (`Hours × Days`, 30-min)**: supports painting 7×48 half-hour slots per floor with colored preset chips (`Slot 1..4`, `Away`, `Off`), mouse click/drag painting, Weekday/Weekend/All-day fill shortcuts, copying from/applying to other floors, resetting back to default 4-slot times, live current-slot highlighting, dark/light theme support, and EN/IT localization.
  - Added real-time WebSocket API (`smart_zone_heating/get_schedule`, `smart_zone_heating/set_schedule`, `smart_zone_heating/set_schedule_enabled`) persisting changes immediately via `entry.runtime_data` without entry reload and exporting live Overview telemetry.
  - Preserved contiguous `PRESET_NONE` temporary overrides across consecutive identical 30-min blocks and introduced `schedule_paused_hvac` for scheduled `Off` blocks alongside backward-compatible synthesis from v1.x 4-slot start times.
- **Lookahead Management (`Gestione Anticipata` — 1-Hour / Next 2 Cells Guard)**:
  - Added toggle `lookahead_enabled` (default `True`) inside Gear Menu Section 1 (`general_settings`), keeping the initial Setup Wizard clean.
  - Before cold-starting an idle zone, checks the next hour (`+1` and `+2` half-hour cells or upcoming 60m slot transitions): skips ignition and logs a single `ℹ️ [INFO]` notification when `Off` arrives or when `current_temp > (future_target - cold_tolerance)` (for example `16.4 °C > 16.0 - 0.5`).
  - Automatically bypassed if the stove/generator is already active for another floor, never interrupts an already running cycle, honors manual `PRESET_NONE` overrides, and keeps all open-window rules unchanged.
  - Exposed `lookahead_enabled`, `lookahead_inhibited`, and `lookahead_skip_reason` in `climate` attributes, Diagnostics, WebSocket telemetry, and Overview zone badges.
- **Native Home Assistant `Diagnostics`, `Repairs`, & Dynamic Add/Remove Floors**:
  - Added `diagnostics.py` (`async_get_config_entry_diagnostics` + `async_redact_data`) exporting sanitized config, generator phase/cooldown/Watt state, and per-zone runtime/weekly schedules.
  - Added `repairs.py` creating and auto-clearing translated `unavailable_entities` Repair issues when critical hardware remains unavailable past the 5s debounce window.
  - Added `zone_add` and `zone_remove` flows inside Gear Menu Section 2 (`zones_select`) with automatic Entity Registry cleanup and `cooldown_zone_id` / `manual_safety_zone_id` rebinding.

### Changed
- **Thematic 5-Section Gear Menu Reorganization & Default Schedule Setup**:
  - Reorganized the Gear Menu (`OptionsFlow`) cleanly by functional theme:
    1. `general_settings` — System, Tolerances & Schedule Slots (`system_name`, `cold_tolerance`, `hot_tolerance`, `lookahead_enabled`, `slot_1_name`..`slot_4_name`).
    2. `zones_select` — Zones / Floors, Presets & Windows (moved right after climate/slot settings for daily convenience, including `zone_add` / `zone_remove`).
    3. `generator_power` — Heat Generator & Watt Sensor (`heater_entity`, `use_power_sensor`, `power_sensor`, `power_threshold_watt`, `power_grace_seconds`).
    4. `plant_safety` — Plant Safety & Switch Protection (`cooldown_*`, `manual_safety_*` validated against active Watt monitoring, plus `exclusive_control`).
    5. `notifications` — Notifications & Reminders (`notify_service`, `notify_level`, `notify_repeat_enabled`, intervals).
  - Removed the manual time/slot configuration step (`schedule_hours`) from the initial Setup Wizard and removed redundant schedule checkboxes from `OptionsFlow`, initializing default 4-slot boundaries (`07:00`, `13:00`, `18:00`, `22:00`) automatically.
- **Organic EN/IT Manual & Documentation Overhaul (`README.md`, `docs/IT.md`, `docs/EN.md`)**:
  - Restructured both manuals from a clean general architecture overview (`Section 2`) into uniform dedicated feature deep-dives (`Section 3.1–3.8`: Window Management, Exclusive Control, Tolerances/Presets, 7×48 Weekly Panel, 1-Hour Lookahead, Watt Lifecycle/Cooldown/Manual Safety, Fail-Safe/Repairs, and Logbook/Notifications) with synchronized `DOC_SECTION_ANCHORS` across all config/options help links.
- **Modern HA `2026.12.2` Architecture & Full `i18n` Entity Translations**:
  - Migrated all platforms, config flows, and WebSocket endpoints from `hass.data[DOMAIN]` to typed `SmartZoneConfigEntry = ConfigEntry[SmartZoneHeatingCoordinator]` (`entry.runtime_data`).
  - Migrated `SmartZoneHeatingOptionsFlow` to native `self.config_entry` and `ConfigFlowResult`, and added `PARALLEL_UPDATES = 0` across all entity platforms.
  - Converted `strings.json` to English source (aligned with `translations/en.json` and `translations/it.json`), added `_attr_translation_key` + `_attr_translation_placeholders` across all entities while preserving existing `unique_id`s, and switched `HeaterDiagnosticSensor` / `ZoneValveDiagnosticSensor` to localized `SensorDeviceClass.ENUM` states.
  - Decoupled coordinator multiple-inheritance mixins into explicit Protocol-typed collaborators (`NotificationManager`, `SwitchController`, `GeneratorLifecycleManager`), eliminating all runtime `NotImplementedError` stubs and `# NOSONAR` suppressions and clearing all extended Ruff warnings (`PLR0915`, `PLR0911`, `PLR0913`, `PLR5501`, `PERF401`, `PLC0207`, `RUF012`).

### Fixed
- Guarded one-time `EVENT_HOMEASSISTANT_STARTED` / `EVENT_HOMEASSISTANT_STOP` listener cleanup via `_register_one_time_listener` in `__init__.py` to eliminate `Unable to remove unknown job listener` errors on config entry reload/unload.
- Fixed `zone_add` default zone name placeholder argument in `config_flow.py` (`build_zone_setup_schema(next_idx, next_idx)`) and exposed `{slot_1_name}`..`{slot_4_name}` placeholders cleanly.

## [1.2.0] - 2026-12-13

### Added
- **4 Customizable Schedule Slots (`Slot 1`..`Slot 4`)**:
  - Replaced the fixed Day/Night schedule with 4 customizable slots (`slot_1`..`slot_4`, default `"Fascia 1"`..`"Fascia 4"`) supporting custom names, individual enable/disable toggles (globally and per floor), and start times managed strictly inside the Setup Wizard and Gear Menu to keep the Device Page Controls uncluttered (`[SZH] Programmazione Oraria` master toggle only).
  - Preserved backward compatibility for existing v1.1.x entries using `day_start_time`, `temp_day`, or `morning`/`afternoon`/`evening`/`night`.
- **`Info` Notification Level & Configurable Repeat Reminders**:
  - Added `info` to `NOTIFY_LEVELS` (`Off` -> `Error` -> `Warning` -> `Info` -> `Debug`), emitting `ℹ️ [INFO]` notifications for key operational transitions (heater/valve ON/OFF, thermostat mode/preset/temp changes, schedule transitions, cooldown start/end, window cancellation/restoration) while keeping exclusive-control reverts at `Debug` (`🔧 [DEBUG]`).
  - Added configurable repeat notifications (`notify_repeat_enabled`, `notify_error_repeat_minutes` default `10` min, `notify_warning_repeat_minutes` default `30` min) inside Wizard & Gear Menu Section 6 to periodically remind on unresolved Errors (`Problema Sensori`) and active Warnings (manual ignition, cooldown fallback, open window pause) until resolved.
- **Dynamic Per-Floor Window Sensor Groups & HVAC Inhibition**:
  - Added multi-select `window_sensors`, `window_enabled` toggle, and configurable `window_delay_minutes` (default `30` min) per floor in Wizard and Gear Menu.
  - Added dynamic `[SZH] Finestre <Zone>` diagnostic `binary_sensor` (`device_class: window`, hidden when no sensors are configured) aggregating each floor's window sensors.
  - When a floor's heating is idle and a window opens, its thermostat immediately turns `OFF` (inhibiting heating) and automatically restores `HEAT` when all windows close. When a floor is actively heating, opening a window sends an immediate `Warning` notification and starts the configurable countdown timer, turning the thermostat `OFF` if still open at expiry or cancelling cleanly if closed early.
- **Reorganized 6-Section Gear Menu (`OptionsFlow`) & Optional Wizard Notifications Step**:
  - Restructured the Gear Menu (`Configure`) into 6 direct, non-overlapping sections (`General & Tolerances`, `Heat Generator & Dissipation`, `Watt Sensor & Manual Safety`, `Schedule Slots`, `Zones / Floors`, and `Notifications`), including in-place editing of `system_name`, `zone_name`, `valve_entity`, and `temp_sensor` (excluding SZH diagnostic mirror sensors).
  - Added optional Step 4 (`notifications`) at the end of the initial Setup Wizard (`flow_helpers.py` modularization).
  - Added per-step Markdown documentation links in Config/Options flow descriptions pointing directly to each matching section in `docs/IT.md` and `docs/EN.md`.

### Changed
- **Native Mermaid Architecture, State Machine & Sequence Diagrams**:
  - Replaced legacy static `docs/assets/*.svg` diagrams in `README.md`, `docs/IT.md`, and `docs/EN.md` with up-to-date native Mermaid diagrams (`flowchart`, `stateDiagram-v2`, and `sequenceDiagram`) reflecting v1.2.0 4-slot schedules, cold/hot tolerances, window monitoring, Watt lifecycle, and hydraulic valve/heater ordering.
- **Clean Device Page (Consolidated Configuration into Gear Menu)**:
  - Removed all `EntityCategory.CONFIG` entities (`Tolleranza Freddo`, `Tolleranza Caldo`, `Sensore <Zone>`, `Notifiche`, `Notifiche: Livello`) and deprecated `time`/`number`/`select` platforms so the Device page cleanly exposes only daily `Controls` and read-only `Diagnostics`.
  - Added automatic Entity Registry cleanup in `__init__.py` to remove obsolete `number`, `select`, `time`, and legacy `switch` entities during upgrades.
- **Separate Cold & Hot Tolerances (`cold_tolerance` / `hot_tolerance`)**:
  - Replaced single symmetric `hysteresis` with independent `cold_tolerance` and `hot_tolerance` settings (`0.0 °C` to `2.0 °C`, step `0.1 °C`, default `0.3 °C`) configured in the Gear Menu (`General & Tolerances`), aligning control with Home Assistant `GenericThermostat` thresholds (`current <= target - cold_tolerance` to start heating, `current >= target + hot_tolerance` to stop, with a strict `< target` non-oscillation guard when both tolerances are `0.0 °C`) and migrating legacy `hysteresis` values seamlessly.
- **Home Assistant `2026.12.2` Alignment**:
  - Updated `ClimateEntity` properties (`_attr_native_temperature_unit`, `native_current_temperature`, `native_target_temperature`) and upgraded the Docker test/sandbox environment and simulation fixtures to Home Assistant `2026.12.2` (Python `3.14.10`).

### Fixed
- **Fixed Preset Temperatures vs. Temporary Override (`PRESET_NONE`)**:
  - Manual target temperature adjustments via the thermostat card (`async_set_temperature`) no longer overwrite the active preset's saved temperature; instead, they apply a temporary target temperature and switch `preset_mode` to native `none` (`Nessuno` / `None`), automatically resetting on the next scheduled slot transition or manual preset selection.
- **Immediate In-Memory Reload & Power Toggle Isolation**:
  - Fixed `apply_options_in_place()` and `ZoneRuntimeState.update_from_config()` to refresh all general, tolerance, notification, and zone hardware fields immediately, and ensured unchecking `use_power_sensor` stops Watt tracking and manual-ignition safety without erasing the saved `power_sensor`.
  - Improved `Stato Sistema` reporting when zones are paused by open windows while other zones remain idle (`Inattivo (Finestra: <Zone>)`).

## [1.1.1] - 2026-11-14

### Fixed
- **Immediate Persistence and In-Memory Application of `power_threshold_watt` in `OptionsFlow`**:
  - Added step-by-step persistence (`_persist_step_options`) across all `SmartZoneHeatingOptionsFlow` wizard steps (`async_step_init`, `async_step_cooldown`, `async_step_power_sensor`, `async_step_manual_safety`) so updated settings (such as `power_threshold_watt`) are saved immediately to `entry.data` and `entry.options` even if the dialog is closed before the final step.
  - Added `apply_options_in_place()` and `_load_advanced_settings()` on `SmartZoneHeatingCoordinator` to immediately apply new options in memory and re-evaluate manual ignition and cooldown thresholds, paired with `async_schedule_reload` on wizard completion.

## [1.1.0] - 2026-11-14

### Added
- **Generator Lifecycle Estimation (`generator_lifecycle.py`)**: Dedicated state machine estimating the real-time lifecycle phase of the heat generator (`OFF`, `STARTING`, `RUNNING`, `STOPPING_COOLDOWN`, `MANUAL_OVERRIDE`) via Watt power monitoring with automatic fallback to the safety cooldown timer.
- **Standardized `[SZH]` Entity Naming**: All entities created by the integration are now prefixed with `[SZH] <Entity Name>` (e.g., `[SZH] Generatore`, `[SZH] Termostato Piano 1`, `[SZH] Stato Sistema`) for immediate discovery and filtering in Home Assistant.
- **Structured Friendly-Name Notifications**: Notifications and Activity Logbook (`SZH`) now use entity `friendly_name` labels instead of raw `entity_id`s and format messages with clear `Status:`, `Reason:`, and `Value:` lines (`ℹ️[SZH] - <motivo>`).
- **Hydraulically Safe Actuation Ordering**: Guarantees that required zone valves open *before* turning on the heat generator (blocking generator startup if all demanding valves are `unavailable`) and that the heat generator turns off *before* closing zone valves.

### Changed
- **Modular Entity Architecture (`entity.py`)**: Consolidated common entity logic, device info, and Home Assistant `Context` propagation into `SmartZoneBaseEntity` and `SmartZoneEntity`.
- **Non-Destructive Dynamic Entity Visibility**: Dynamic configuration entities (`Ora Giorno`, `Ora Notte`, `Notifiche: Livello`) now use `RegistryEntryHider.INTEGRATION` instead of destructive entity registry removal.
- **Unified Documentation Structure**: Consolidated Italian and English manuals under `docs/IT.md` and `docs/EN.md`.

## [1.0.1] - 2026-11-01

### Added
- **Expressive System State (`Stato Sistema`)**: Displays active zone names directly in the status string (e.g., `Riscaldamento: Piano 1, Piano 2`, `Smaltimento: Piano 1 (85W)`, `Accensione manuale: Piano 1 (120W)`, `Problema: TP2 - Deumidificatore`, `Inattivo (Fuori Casa)`).
- **Startup Initialization Grace Period**: Suppresses false `Problema Sensori` / unavailability alerts during Home Assistant boot and for 30 seconds after startup so slower integrations (Wi-Fi, Zigbee) can finish initializing cleanly.

### Fixed
- **Logbook "What happened" (*Cosa è successo*) Causality**: Preserved exact Home Assistant `Context` ID across state writes, `logbook_entry` events, `Problema Sensori` transitions (`OK -> Problema` / `Problema -> OK`), and `switch.turn_on`/`turn_off` calls so the Activity Details dialog links the root cause (temperature sensor change, thermostat setpoint/mode change, unavailable sensor/switch, or manual switch toggle).
- **False Exclusive Control Reverts on Slow Wi-Fi Switches**: Added in-flight command tracking (`_pending_switch_cmd`) and clean recovery from `unavailable`/`unknown` states so slower Wi-Fi relays (e.g., Tapo plugs taking 2–4s to report state) do not trigger false `ripristino stato (controllo esclusivo)` commands when faster Zigbee relays update first.

## [1.0.0] - 2026-10-31

### Added
- **Multi-Zone Native Thermostats (`climate`)**: Support for $1 \dots 10$ independent thermal zones with `Heat`/`Off` modes and `Day`, `Night`, and `Away` presets.
- **Smart Heat Dissipation (Watt-Driven Primary + Timer Fallback)**: Keeps a designated cooldown valve open after the heat generator turns off until power drops below the Watt threshold, with automatic timer fallback.
- **Manual Ignition Safety**: Automatically opens a safety zone valve when generator power exceeds the Watt threshold while thermostats are idle.
- **Exclusive Switch Control**: Option to hide managed physical switches in Home Assistant and immediately revert unauthorized manual state changes.
- **Rationalized Device Page UI**:
  - **Controlli (Controls)**: Ordered with Zone Thermostats first, followed by `Attiva Termostati`, `Fuori Casa`, and `Giorno/Notte` (with dynamic `Ora Giorno` / `Ora Notte` time entities appearing immediately below when enabled).
  - **Configurazione (Configuration)**: `Isteresi`, `Sensore <Zona>`, and `Notifiche` (with dynamic `Notifiche: Livello` appearing immediately below when enabled).
  - **Diagnostica (Diagnostics)**: Live status sensors for `Stato Sistema`, `Problema Sensori`, `Timer Smaltimento`, `Generatore`, `Consumo Generatore`, `Temperatura <Zona>`, and `Valvola <Zona>`.
- **Multi-Page Advanced Settings (`OptionsFlow`)**: Conditional step-by-step configuration via the integration gear icon with 1–2 line explanations under every field.
- **Unified Logbook & Debug Attribution**: Consistent `SZH` entries in Home Assistant's Activity Logbook and `[SZH]` notifications across `Error`, `Warning`, and `Debug` levels.
- **Documentation**: Complete Italian (`docs/IT.md`) and English (`docs/EN.md`) manuals.
