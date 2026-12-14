# Task Progress & Architectural Tracking (`develop` — v2.0.0)

> Milestone roadmap approved by user on 2026-12-14 targeting **v2.0.0** (minimum Home Assistant **`2026.12.2`**, Python **`3.14.10`**).

---

## 🚀 Roadmap v2.0.0

### Milestone 1 — Visual Weekly Schedule (`Ore × Giorni`, 30-min, Per-Zona, Panel + Lovelace Card)
- [x] **1.1 Backend Model & Migration (`const.py`, `models.py`, `coordinator.py`)**:
  - `WEEKDAYS` (`mon`..`sun`), 48 half-hour slots/day (`00:00..23:30`), canonical values (`slot_1`..`slot_4`, `away`, `off`).
  - Automatic migration helper generating `weekly_schedule` from legacy/v1.2.0 4-slot times so upgrades remain seamless.
  - Coordinator weekly evaluation with continuous-block temporary override preservation (`PRESET_NONE`) and `schedule_paused_hvac` for `"off"` blocks.
- [x] **1.2 WebSocket API & Frontend Registration (`websocket_api.py`, `__init__.py`, `manifest.json`)**:
  - Commands `smart_zone_heating/get_schedule`, `smart_zone_heating/set_schedule`, `smart_zone_heating/set_schedule_enabled`.
  - Static serving (`/smart_zone_heating_static`) via `StaticPathConfig`, `add_extra_js_url`, and sidebar panel via `panel_custom.async_register_panel`.
- [x] **1.3 Vanilla ES-Module UI (`frontend/szh-schedule-card.js`)**:
  - Shared Web Component (`<szh-schedule-panel>` sidebar + `<szh-schedule-card>` dashboard card with visual Card Picker metadata).
  - Zone selector tabs, colored preset palette (`Fascia 1..4` + `Fuori Casa` + `Spento`), 7×48 pointer click/drag painting, Feriali/Weekend/Copy/Apply-All shortcuts, dirty state & save/discard, current slot highlight, EN/IT UI, HA dark/light theme support, and XSS-safe DOM construction.
- [x] **1.4 Weekly Schedule Tests & Live Sandbox Verification**:
  - Full `pytest` coverage (`test_weekly_schedule.py`: `weekly_schedule` evaluation, `off`/`away` blocks, `PRESET_NONE` continuity, v1.2->v2.0 synthesis, WebSocket API).
  - Live HTTP serving verification in `ha-smart-zone-test` (`http://localhost:8123/smart_zone_heating_static/szh-schedule-card.js`).

### Milestone 2 — HA `2026.12.2` Modernization, Quality Scale & Refactor
- [x] **2.1 HA `2026.12.2` APIs & Code Quality**:
  - Bumped `hacs.json` minimum Home Assistant to `"2026.12.2"` and `manifest.json` / `INTEGRATION_VERSION` to `"2.0.0"`.
  - Adopted `SmartZoneConfigEntry = ConfigEntry[SmartZoneHeatingCoordinator]` (`entry.runtime_data`).
  - Modernized `SmartZoneHeatingOptionsFlow` (native lazy `self.config_entry`, `ConfigFlowResult`).
  - Fixed all extended Ruff audit findings (`PLR0915`, `PLR0911`, `PLR0913`, `PLR0917`, `PLR5501`, `PERF401`, `PLC0207`, `RUF012`), removed `# NOSONAR`, added `PARALLEL_UPDATES = 0`.
- [x] **2.2 Native HA Diagnostics, Repairs & Dynamic Zones**:
  - Added `diagnostics.py` (`async_get_config_entry_diagnostics` + `async_redact_data`).
  - Added Home Assistant Repairs (`repairs.py` / `issue_registry`) for unavailable critical entities.
  - Added `zone_add` / `zone_remove` inside Gear Menu Section 5 with registry cleanup & cooldown/manual safety re-binding (`test_diagnostics_repairs_and_zones.py`).
- [x] **2.3 Full EN/IT `i18n` & Mixin Architecture Refactor**:
  - Converted `strings.json` to English source aligned with `translations/en.json` & `translations/it.json`, added `_attr_translation_key` + `_attr_translation_placeholders` and `SensorDeviceClass.ENUM` states while preserving existing `unique_id`s.
  - Decoupled `CoordinatorNotificationMixin`, `CoordinatorSwitchMixin`, `CoordinatorGeneratorLifecycleMixin` into typed collaborators (`NotificationManager`, `SwitchController`, `GeneratorLifecycleManager` + `Protocol`s) with zero `NotImplementedError` stubs.
- [x] **2.4 Docs, Mermaid Diagrams, Changelog & Quality Gates**:
  - Updated `README.md`, `docs/IT.md`, `docs/EN.md`, `AGENTS.md`, `.dev-tools/README.md`, and `CHANGELOG.md` for `v2.0.0`.
  - Verified full Docker `test-runner` (31 scenarios), strict `.ruff.toml` + extended Ruff, and `ha-smart-zone-test`.

---

## ✅ Completed Milestones
- [x] **v1.2.0** (`7d40a17`, published 2026-12-13): 4 customizable schedule slots, fixed presets + `PRESET_NONE` override, `Info` notifications + configurable Error/Warning repeat reminders, dynamic per-floor window sensor groups, cold/hot tolerances, 6-section Gear Menu consolidation, Mermaid docs, and HA `2026.12.2` test baseline.
