# Task Progress & Architectural Tracking (`develop`)

> Milestone `v2.1.0` released (`7d60db1`, 2026-12-15). Active work on `develop` includes **`v2.2.0` (Companion App Notification Channels)** and **`v2.2.1` (Timed Manual Override, Unified Watt Cooldown & Glitch Resilience)**.

---

## 🔄 Active Work (`develop`)

### Milestone `v2.2.1` — Timed Manual Override, Unified Cooldown Timer & Glitch Resilience
- [x] **Fixed-Duration Manual Override & Diagnostic Counter (`const.py`, `models.py`, `coordinator.py`, `climate.py`, `sensor.py`, `flow_helpers.py`, `config_flow.py`, `diagnostics.py`, `websocket_api.py`, `szh-schedule-card.js`)**: Implemented `CONF_MANUAL_OVERRIDE_MINUTES` (default `180 min`, persisting across intermediate schedule changes until expiry, `0` = next block), `ZoneOverrideRemainingSensor`, `RestoreEntity` timer recovery, Overview countdown pills, and Section 1a Settings UI.
- [x] **Unified Cooldown Valve Timer & Reload Persistence (`generator_lifecycle.py`, `coordinator.py`, `sensor.py`)**: Switched Watt-monitored cooldown so `cooldown_minutes` starts once `Watt < power_threshold_watt` and resets whenever power rises back above threshold (fixing post-purge `Manual Override` false alerts), while retaining immediate countdown at shutdown without Watt monitoring and `RestoreEntity` persistence across reloads.
- [x] **Transient Temp Sensor Glitch Grace (`coordinator.py`, `models.py`)**: Added 5 s `TEMP_SENSOR_UNAVAILABLE_GRACE_SECONDS` hold on `unavailable` room sensors so sub-second dropouts never bounce the generator.
- [x] **Translations & Documentation (`strings.json`, `translations/*.json`, `README.md`, `docs/{IT,EN}.md`, `CHANGELOG.md`)**: Updated IT/EN UI strings, Mermaid lifecycle/sequence diagrams, and manuals.
- [x] **Automated Tests & Full Verification**: Updated/added tests in `test_config_flow.py`, `test_generator_lifecycle_and_safety.py`, and `test_schedule_away_and_restore.py` (`44 passed`, `92%` coverage), and verified strict/extended Ruff, Hassfest, translation parity, doc anchors, and live `ha-smart-zone-test`.

### Milestone `v2.2.0` — Companion App Notification Channels (`notifier.py`)
- [x] **Platform-Aware Channels & Priorities (`notifier.py`, `coordinator.py`, `generator_lifecycle.py`, `switch_controller.py`)**: Implemented `SZH Error` (`high`/`ttl: 0`/`time-sensitive`) on first Error, `Info`-level settings on Error repeats & Recovery, default delivery on `Warning`/`Info`, and silent `SZH Debug` (`min`/`passive`), with per-channel replacement tags and Android/iOS detection.
- [x] **Version, Translations & Docs (`manifest.json`, `const.py`, `strings.json`, `translations/*.json`, `README.md`, `docs/{IT,EN}.md`, `CHANGELOG.md`)**: Updated to `2.2.0` and documented mobile notification channel table.
- [x] **Automated Tests & Full Verification**: Extended `conftest.py` notification capture with `data`, added `test_mobile_app_notification_channels_ios_android_and_non_mobile` + channel assertions in `test_schedule_away_and_restore.py` and `test_window_groups.py` (`40 passed`, `92%` coverage), and verified Ruff, Hassfest, and live `ha-smart-zone-test`.

---

## 🚀 Completed Milestones

### Milestone `v2.1.0` (Released 2026-12-15, `7d60db1`)
- [x] **CI Cleanup & Dependabot Hygiene (`7576f7c`)**: Closed stale Dependabot PRs/branches, pinned `actions/checkout` v7.0.1 and `hassfest` SHAs, configured Python 3.14 constraint.
- [x] **Core Backend (`const.py`, `models.py`, `migration.py`, `__init__.py`, `coordinator.py`, `climate.py`, `diagnostics.py`)**: Replaced fixed 4 per-zone slots with `1..10` globally shared presets + global `temp_away`; implemented `VERSION = 3` migration (`v1.x`/`v2.0` -> `v2.1`).
- [x] **ConfigFlow & Gear Menu Submenu (`flow_helpers.py`, `config_flow.py`)**: Added Wizard `preset_count` (`1..10`) + Step 1b (`preset`), simplified Step 2 zones, and built Section 1 submenu (`system_settings` + `presets_select` with add/edit/remove & `"off"` calendar cleanup).
- [x] **WebSocket, Frontend Card, Translations & Docs (`websocket_api.py`, `szh-schedule-card.js`, `strings.json`, `translations/*.json`, `docs/{IT,EN}.md`, `README.md`, `CHANGELOG.md`, `AGENTS.md`)**: Dynamic preset palette (`1..10`), IT/EN preset terminology, anchored help links.
- [x] **Automated Tests & Full Verification**: Updated test fixtures and suites (`39 passed`, `92%` coverage), added dynamic preset CRUD, `v2.0->v2.1` migration, and active-preset-removal reload regression tests, verified strict/extended Ruff, translation parity, doc anchors, Hassfest, and live `ha-smart-zone-test` (`a9925be`).

---

## 🚀 Completed Milestones

### Milestone `v2.0.0` (Released 2026-12-15)

### Milestone 1 — Dual-Tab Sidebar Panel (`Overview` + `Weekly Schedule`) & Config Streamlining
- [x] **1.1 Backend Model & Migration (`const.py`, `models.py`, `coordinator.py`)**:
  - `WEEKDAYS` (`mon`..`sun`), 48 half-hour slots/day (`00:00..23:30`), canonical values (`slot_1`..`slot_4`, `away`, `off`).
  - Synthesis helper generating `weekly_schedule` from default 4-slot times (`07:00`, `13:00`, `18:00`, `22:00`) cleanly.
  - Coordinator weekly evaluation with continuous-block temporary override preservation (`PRESET_NONE`) and `schedule_paused_hvac` for `"off"` blocks.
- [x] **1.2 Streamlined 5-Section Thematic Gear Menu (`flow_helpers.py`, `config_flow.py`)**:
  - Removed obsolete Wizard Step 1b (`schedule_hours`) and Gear Menu Section 4 (`schedule_slots`), automating default slot times and reorganizing `OptionsFlow` by functional theme (`1. general_settings`, `2. zones_select`, `3. generator_power`, `4. plant_safety` with Watt dependency validation & `exclusive_control`, `5. notifications`).
- [x] **1.3 WebSocket API & Frontend Registration (`websocket_api.py`, `__init__.py`, `manifest.json`)**:
  - Commands `smart_zone_heating/get_schedule`, `smart_zone_heating/set_schedule`, `smart_zone_heating/set_schedule_enabled` plus live Overview telemetry (`entity_ids`, `tracked_entity_ids`, generator/Watt/window countdown).
  - Static serving (`/smart_zone_heating_static`) via `StaticPathConfig`, `add_extra_js_url`, sidebar panel via `panel_custom.async_register_panel`, and guarded one-time listener unload cleanup (`_register_one_time_listener`).
- [x] **1.4 Vanilla ES-Module UI (`frontend/szh-schedule-card.js`)**:
  - Dual-tab `<szh-schedule-panel>` (`Overview` default tab with live system banner, quick toggles, & interactive floor cards + `Schedule` tab with 7×48 click/drag grid) and `<szh-schedule-card>` (default schedule card or optional `view: overview`), EN/IT UI, HA dark/light theme support, and XSS-safe DOM construction.
- [x] **1.5 1-Hour Gestione Anticipata & v1->v2 Migration (`const.py`, `models.py`, `migration.py`, `coordinator.py`, `config_flow.py`, UI & Docs)**:
  - `lookahead_enabled` toggle (default `True`) integrated into Gear Menu Section 1 (`general_settings`).
  - Removed active Smart Piggyback and 30m cutoff in favor of inspecting the next hour (2× 30-min cells / 60-min transition) before cold starts: skips ignition with one `Info` notification when `Off` arrives or `current_temp > (future_target - cold_tolerance)`, ignored whenever another floor already keeps the generator active.
  - Added isolated `migration.py` + `async_migrate_entry` (`VERSION = 2`) migrating `v1.0`/`v1.1`/`v1.2` config entries cleanly onto `v2.0`, cleaning obsolete `number`/`select`/`time`/`switch` registry entities, and preserving `RestoreEntity` legacy preset compatibility.
- [x] **1.6 Weekly Schedule, Overview & Reload Tests**:
  - `pytest` coverage (`test_weekly_schedule.py`, streamlined `test_config_flow.py`, `test_diagnostics_repairs_and_zones.py` including post-startup reload listener regression test).
  - Live HTTP & reload verification in `ha-smart-zone-test`.

### Milestone 2 — HA `2026.12.2` Modernization, Quality Scale & Refactor
- [x] **2.1 HA `2026.12.2` APIs & Code Quality**:
  - Bumped `hacs.json` minimum Home Assistant to `"2026.12.2"` and `manifest.json` / `INTEGRATION_VERSION` to `"2.0.0"`.
  - Adopted `SmartZoneConfigEntry = ConfigEntry[SmartZoneHeatingCoordinator]` (`entry.runtime_data`).
  - Modernized `SmartZoneHeatingOptionsFlow` (native lazy `self.config_entry`, `ConfigFlowResult`).
  - Fixed all extended Ruff audit findings (`PLR0915`, `PLR0911`, `PLR0913`, `PLR0917`, `PLR5501`, `PERF401`, `PLC0207`, `RUF012`), removed `# NOSONAR`, added `PARALLEL_UPDATES = 0`.
- [x] **2.2 Native HA Diagnostics, Repairs & Dynamic Zones**:
  - Added `diagnostics.py` (`async_get_config_entry_diagnostics` + `async_redact_data`).
  - Added Home Assistant Repairs (`repairs.py` / `issue_registry`) for unavailable critical entities.
  - Added `zone_add` / `zone_remove` inside Gear Menu Section 2 (`zones_select`) with registry cleanup & cooldown/manual safety re-binding (`test_diagnostics_repairs_and_zones.py`).
- [x] **2.3 Full EN/IT `i18n` & Mixin Architecture Refactor**:
  - Converted `strings.json` to English source aligned with `translations/en.json` & `translations/it.json`, added `_attr_translation_key` + `_attr_translation_placeholders` and `SensorDeviceClass.ENUM` states while preserving existing `unique_id`s.
  - Decoupled `CoordinatorNotificationMixin`, `CoordinatorSwitchMixin`, `CoordinatorGeneratorLifecycleMixin` into typed collaborators (`NotificationManager`, `SwitchController`, `GeneratorLifecycleManager` + `Protocol`s) with zero `NotImplementedError` stubs.
- [x] **2.4 Docs, Mermaid Diagrams, Changelog & Quality Gates**:
  - Updated `README.md`, `docs/IT.md`, `docs/EN.md`, `AGENTS.md`, `.dev-tools/README.md`, and `CHANGELOG.md` for `v2.0.0`.
  - Verified full Docker `test-runner` (31 scenarios), strict `.ruff.toml` + extended Ruff, and `ha-smart-zone-test`.

---

## ✅ Completed Milestones
- [x] **v1.2.0** (`7d40a17`, published 2026-12-13): 4 customizable schedule slots, fixed presets + `PRESET_NONE` override, `Info` notifications + configurable Error/Warning repeat reminders, dynamic per-floor window sensor groups, cold/hot tolerances, 6-section Gear Menu consolidation, Mermaid docs, and HA `2026.12.2` test baseline.
