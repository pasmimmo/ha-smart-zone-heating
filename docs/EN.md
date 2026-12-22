# 🇬🇧 Smart Zone Heating — Complete Documentation (English)

**[⬅️ Back to Main README](../README.md)** | **[🇮🇹 Leggi in Italiano](IT.md)**

---

## 📑 Table of Contents

1. [Overview & Use Cases](#1-overview--use-cases)
2. [How the System Works (High-Level Overview)](#2-how-the-system-works-high-level-overview)
3. [Features Deep Dive](#3-features-deep-dive)
   - [3.1 Per-Floor Window Management](#31-per-floor-window-management)
   - [3.2 Exclusive Switch Control](#32-exclusive-switch-control)
   - [3.3 Cold/Hot Tolerances and Fixed vs Temporary Presets](#33-coldhot-tolerances-and-fixed-vs-temporary-presets)
   - [3.4 7×48 Weekly Schedule & Sidebar Panel](#34-748-weekly-schedule--sidebar-panel)
   - [3.5 Lookahead Management (1-Hour Horizon)](#35-lookahead-management-1-hour-horizon)
   - [3.6 Generator Lifecycle, Heat Dissipation & Manual Ignition Safety](#36-generator-lifecycle-heat-dissipation--manual-ignition-safety)
   - [3.7 Sensor Fail-Safe & Home Assistant Repairs](#37-sensor-fail-safe--home-assistant-repairs)
   - [3.8 Activity Logbook (SZH) & Notification System](#38-activity-logbook-szh--notification-system)
4. [Installation & Upgrading](#4-installation--upgrading)
5. [Initial Setup Wizard](#5-initial-setup-wizard)
6. [Device Page: Controls & Diagnostics](#6-device-page-controls--diagnostics)
7. [System Configuration (Gear Menu — 5 Sections)](#7-system-configuration-gear-menu--5-sections)
8. [Local Development & Testing](#8-local-development--testing)

---

## 1. Overview & Use Cases

**Smart Zone Heating** (`smart_zone_heating`) is a custom **Home Assistant** integration designed to orchestrate multi-zone hydronic heating systems ($1 \dots 10$ floors or independent thermal zones) equipped with **motorized zone valves** and a common **Heat Generator** controlled by a dry-contact / relay switch (pellet hydro-stoves, wood thermo-stoves, biomass or traditional boilers, heat pumps).

### Why Generic Thermostats Fall Short
Hydronic installations shared across multiple zones with thermal inertia expose three classic risks when controlled by standalone thermostats:

1. **Hydraulic blockage during cooldown:** when rooms hit setpoint and the relay turns off the generator, the flame and heat exchanger remain hot for several minutes. Closing every zone valve immediately forces the circulation pump against a dead-ended loop, causing **overheating or safety lockouts**.
2. **Unsafe actuation ordering:** starting the heat generator before a zone valve opens—or closing valves before turning off the generator—stresses the circulation pump.
3. **Unattended manual ignition:** if someone lights the stove directly from its physical front panel while Home Assistant thermostats are idle, all zone valves stay closed unless power draw is monitored and a relief valve is opened automatically.

**Smart Zone Heating** unifies the entire plant inside **a single Home Assistant Device**, coordinating valves, generator, weekly schedules, window groups, and diagnostics under standardized **`[SZH]`** entity names.

---

## 2. How the System Works (High-Level Overview)

On every sensor change or schedule boundary, the central coordinator evaluates all zones in four clean steps:

1. **Collect live plant state:** reads room temperatures, window group states, active weekly preset blocks (or manual thermostat overrides), global *Away* mode, and generator electrical draw (if a Watt sensor is configured).
2. **Compute thermal demand:** each zone compares its room temperature against its setpoint using **Cold/Hot tolerances**, applying active operational guards such as **Window Management** and **Lookahead Management**.
3. **Actuate with hydraulic priority:**
   - On startup, opens the demanding zone valves **first**, verifies valve availability, and only then switches on the common **Heat Generator**.
   - Once all zones are satisfied, turns off the **Heat Generator first**, then enters **Residual Heat Dissipation** keeping a designated cooldown valve open.
   - Physical relays can optionally be protected by **Exclusive Switch Control**.
4. **Supervise safety & telemetry:** monitors unavailable devices (**Fail-Safe & Repairs**), manual ignitions via Watts, and records **Activity Logbook (`SZH`)** entries and **Notifications**.

> 💡 Each specialized capability referenced above is covered step-by-step in **[3. Features Deep Dive](#3-features-deep-dive)**.

### System Architecture

```mermaid
flowchart LR
    subgraph IN["1. Inputs & Sensors"]
        T["Zone Temperature Sensors 1..N"]
        W["Per-Floor Window Sensor Groups"]
        P["Generator Power Sensor (W)"]
        S["Weekly 7x48 Schedule & Overrides"]
    end

    subgraph CORE["2. Smart Zone Heating Coordinator"]
        TH["Thermal Demand (Cold / Hot Tolerances)"]
        GRD["Operational Guards (Windows & Lookahead)"]
        FS["Sensor Fail-Safe & HA Repairs"]
        LC["Generator Lifecycle & Hydraulic Ordering"]
    end

    subgraph OUT["3. Actuators, UI & Alerts"]
        VZ["Zone Valves 1..N"]
        HG["Common Heat Generator"]
        UI["Overview/Schedule Panel, Thermostats & Diagnostics"]
        LOG["SZH Logbook & Notifications"]
    end

    T --> TH
    S --> TH
    W --> GRD
    T --> FS
    TH --> GRD
    GRD --> LC
    P --> LC
    FS --> LC
    LC --> VZ
    LC --> HG
    CORE --> UI
    CORE --> LOG
```

### Lifecycle & Core State Machine

```mermaid
stateDiagram-v2
    [*] --> OFF

    state "OFF - System Idle" as OFF
    state "STARTING - Demand Sent (waiting Watt)" as STARTING
    state "RUNNING - Active Heating" as RUNNING
    state "STOPPING_COOLDOWN - Heat Dissipation" as COOLDOWN
    state "MANUAL_OVERRIDE - Manual Ignition (Warning)" as MANUAL

    OFF --> STARTING: Heat demand with Watt monitoring enabled
    OFF --> RUNNING: Heat demand without Watt sensor or Watt >= threshold
    STARTING --> RUNNING: Power >= Watt threshold
    OFF --> MANUAL: Thermostats idle and Watt >= threshold (opens relief valve)
    MANUAL --> RUNNING: Zone thermostat requests heat
    MANUAL --> OFF: Power < Watt threshold

    RUNNING --> COOLDOWN: All zones satisfied (Generator OFF before valves)
    STARTING --> COOLDOWN: Heat demand cleared during startup
    RUNNING --> OFF: All zones satisfied with cooldown disabled

    COOLDOWN --> OFF: "Power < threshold for full timer (or timer expired without Watt sensor)"
    COOLDOWN --> RUNNING: New heat demand resumes heating
```

### Core Hydraulic Sequence

```mermaid
sequenceDiagram
    autonumber
    participant Sensors as Temp & Window Sensors
    participant SZH as SZH Coordinator
    participant Valves as Zone Valves
    participant Gen as Generator & Watt Sensor
    participant Notif as Logbook & Alerts

    Note over Sensors,Notif: Controlled Startup (Valves First)
    Sensors->>SZH: T <= Target - Cold Tolerance
    SZH->>Valves: turn_on Zone Valve
    Valves-->>SZH: Valve confirmed open & available
    SZH->>Gen: turn_on Common Heat Generator
    SZH->>Notif: SZH Logbook + INFO notification
    Gen-->>SZH: Power >= Threshold (RUNNING)

    Note over Sensors,Notif: Shutdown & Heat Dissipation (Generator First)
    Sensors->>SZH: All zones T >= Target + Hot Tolerance
    SZH->>Gen: turn_off Common Heat Generator
    SZH->>Valves: Keep / open Cooldown Valve
    SZH->>Notif: Cooldown started (INFO)
    alt Watt sensor configured
        Gen-->>SZH: Waits for Power < Threshold (after stabilization grace)
        SZH->>SZH: Starts cooldown_minutes countdown (resets if Power >= Threshold)
    else No Watt sensor or sensor offline
        SZH->>SZH: Starts cooldown_minutes immediately at shutdown
    end
    SZH->>Valves: turn_off Cooldown Valve (on expiry)
    SZH->>Notif: Cooldown finished (INFO)
```

---

## 3. Features Deep Dive

Each feature is documented uniformly below (*Purpose*, *Behavior*, and *Where to configure*).

### 3.1 Per-Floor Window Management

* **Purpose:** eliminates wasted heat whenever windows on a floor are left open, distinguishing cleanly between opening a window while idle vs. opening one during an active heating cycle.
* **Behavior:**
  * Each floor can group one or more `binary_sensor` entities (doors, windows, or helpers), aggregated in the diagnostic sensor **`[SZH] Windows <Zone>`**.
  * **Window opened while floor is idle:** immediately sets the zone thermostat to **`OFF`** (inhibited) as long as any sensor remains open. Once all windows close, the thermostat automatically restores **`HEAT`**.
  * **Window opened while floor is actively heating:** sends an immediate **`Warning`** notification and starts a configurable countdown (**default `30 min`**) so quick ventilation does not force an unnecessary stove restart:
    * If all windows close **before expiry**, the shutdown timer cancels cleanly (`INFO`).
    * If still open **when the timer expires**, the thermostat turns **`OFF`** and notifies the user.
  * **Manual `OFF` precedence:** if the user explicitly turns the thermostat `OFF` while a window is open or paused, closing the window later will never unexpectedly turn heating back on.
* **Where to configure:** per floor inside Gear Menu **[Section 2 — Zones, Floors and Windows](#2-zones-floors-and-windows)** (monitoring toggle, sensor multi-select, shutdown delay in minutes).

---

### 3.2 Exclusive Switch Control

* **Purpose:** guarantees that the physical heat generator and zone valve relays strictly follow **Smart Zone Heating**, preventing conflicting dashboard toggles or legacy automations.
* **Behavior:**
  * **Enabled (`ON`):**
    1. Managed physical switches (generator + zone valves) are automatically hidden from standard Home Assistant dashboards (`hidden_by: integration`).
    2. Any manual change that contradicts the coordinator's calculated state is immediately reverted and recorded in the Logbook (`Debug`).
    3. An in-flight grace window prevents false reverts while slower Wi-Fi or Zigbee relays confirm just-sent commands.
    4. Turning the option off (or removing the integration) automatically releases and unhides every physical switch.
  * **Disabled (`OFF`):** physical switches stay visible and the integration operates in *edge-triggered* mode, sending commands only on state transitions.
* **Where to configure:** Gear Menu **[Section 4 — Plant Safety & Switch Protection](#4-plant-safety-and-switch-protection)**.

---

### 3.3 Cold/Hot Tolerances and Fixed vs Temporary Presets

* **Purpose:** provides precise turn-on/turn-off thermal deadbands across globally shared presets while ensuring manual slider adjustments never overwrite saved setpoints.
* **Behavior:**
  * **Independent Cold & Hot Tolerances (`0.0`–`2.0 °C`, step `0.1 °C`, default `0.3 °C`):**
    * **Heat demand starts** when $T_{\text{current}} \le T_{\text{target}} - \text{Cold tolerance}$ (or strictly $< T_{\text{target}}$ when both tolerances are `0.0 °C`, avoiding rapid chattering right on target).
    * **Heat demand stops** when $T_{\text{current}} \ge T_{\text{target}} + \text{Hot tolerance}$.
  * **Global Dynamic Presets (`1..10`) & `Away`:** each global preset (e.g., *Comfort 20.5 °C*, *Eco 19.0 °C*, *Night 18.0 °C*) defines a unique label and fixed target temperature shared across the whole plant. Need different targets per floor? Create up to 10 presets and paint each floor's weekly schedule independently.
  * **Temporary override (`None` / `none`) with configurable timeout:** adjusting target temperature manually switches the floor to a temporary setpoint (`preset_mode = none`):
    * **Timed override (`manual_override_minutes > 0`, default `180 min` / 3 h):** stays active **for the full configured duration** (even across intermediate schedule transitions), then automatically restores the currently scheduled preset (or the previous preset if scheduling is off) and logs an `Info` entry. Remaining time is shown in the **`[SZH] Manual Override Timer <Zone>`** diagnostic sensor and in **Overview** cards.
    * **Classic block-scoped (`0`):** ends at the next scheduled transition, preset selection, *Away* toggle, or thermostat `OFF`.
* **Where to configure:** tolerances, global `Away`, manual override duration (`manual_override_minutes`), and dynamic preset management in **[Section 1 — General Settings and Global Presets](#1-general-settings-and-global-presets)**.

---

### 3.4 7×48 Weekly Schedule & Sidebar Panel

* **Purpose:** gives you a fast, visual workspace to monitor the live heating plant and paint per-floor weekly timetables in 30-minute resolution.
* **Behavior:**
  * New zones start pre-initialized with a sensible default weekly timetable (`07:00–22:00` primary preset, overnight last preset), immediately editable without setup friction.
  * The **Smart Zone Heating** sidebar panel opens across two tabs:
    * **`Overview` tab:** displays generator phase, live Watt draw, dissipation countdown, sensor health alerts, global toggles (*Enable Thermostats*, *Away Mode*, *Weekly Schedule*), and interactive per-floor cards (`+/- 0.5 °C`, global preset chips, `HEAT/OFF`, valve & window status).
    * **`Schedule` tab:** interactive **Hours × Days** matrix (`7 days × 48 half-hour blocks`) per floor, letting you click/drag paint any **`Global Preset (1..10)`**, **`Away`**, or **`Off`**, fill Weekdays/Weekends, copy schedules between floors, or reset defaults.
  * **`Off` blocks:** temporarily pause a floor for that time interval (`schedule_paused_hvac`) and restore `HEAT` on the next active block (respecting manual user `OFF`). Deleting a global preset automatically turns any referencing calendar cells into `Off`.
  * **Manual override continuity (`0` timeout):** when manual override duration is set to `0`, adjacent identical cells (e.g., `Comfort` from `08:00` to `12:00`) form one continuous block so the temporary adjustment lasts until the block switches presets; with timed expiry enabled (default `180 min`), it holds for the configured minutes.
  * Edits save live via WebSocket without reloading the config entry, and the auto-registered Lovelace card **`custom:szh-schedule-card`** *(including optional `view: overview`)* can be embedded on any dashboard.
* **Where to configure:** global enable via **Controls** (`[SZH] Weekly Schedule`) or the sidebar panel; per-floor schedule enable in **[Section 2](#2-zones-floors-and-windows)**.

---

### 3.5 Lookahead Management (1-Hour Horizon)

* **Purpose:** slow-response biomass/pellet generators waste fuel and thermal inertia when starting from cold shortly before a scheduled setback or shutdown. Lookahead Management avoids needless cold starts when an upcoming schedule drop or `Off` block makes ignition counterproductive within the next hour.
* **Behavior:**
  * Evaluated **only before cold-starting an idle zone** following automatic schedules (never cuts off an already running heating cycle, and never overrides manual `None` adjustments).
  * Inspects the floor's next **60 minutes** (upcoming two `30-min` cells):
    1. **Upcoming `Off` block:** if the floor switches to `Off` within 1 hour, ignition is deferred.
    2. **Upcoming lower target:** if target temperature drops within 1 hour, checks the room against the upcoming turn-on threshold ($T_{\text{future}} - \text{Cold tolerance}$). If $T_{\text{current}} > T_{\text{future}} - \text{Cold tolerance}$, startup is deferred; if the room is colder than or equal to that threshold, heating starts normally.
  * **Key safeguard — Generator already active for another floor:** if at least one other floor is already holding the generator ON in the current cycle, there is no cold-start penalty—**Lookahead Management is bypassed** and the zone heats immediately.
  * **Quiet telemetry:** emits a single **`ℹ️ [INFO]`** event when deferring ignition (no spam), leaves open-window rules unchanged, and surfaces status on climate attributes and Overview cards.
* **Where to configure:** single ON/OFF toggle in **[Section 1a — System, Tolerances, Away and Lookahead](#1a-system-tolerances-away-and-lookahead)** (`lookahead_enabled`, enabled by default).

```mermaid
flowchart TD
    Start(["Idle HEAT zone (no open window)"]) --> Demand{"T <= Current target - Cold tol?"}
    Demand -- No --> Idle["Stay idle"]
    Demand -- Yes --> Eligible{"Lookahead ON & NO manual override?"}
    Eligible -- No --> Ignite["Start heating normally"]
    Eligible -- Yes --> OtherOn{"Generator already ON for another floor?"}
    OtherOn -- Yes --> Ignite
    OtherOn -- No --> Look1h["Check next 1 hour (2 schedule cells)"]
    Look1h --> NextOff{"Off arrives within 1 hour?"}
    NextOff -- Yes --> Defer["Defer startup + 1 INFO event"]
    NextOff -- No --> NextDrop{"Future target < current & T > Future - Cold tol?"}
    NextDrop -- Yes --> Defer
    NextDrop -- No --> Ignite
```

| Scenario (`cold_tolerance = 0.5 °C`) | Floor 1 State | Floor 2 (evaluated) | Next Hour Floor 2 | Outcome |
| :--- | :--- | :--- | :--- | :--- |
| **Mild drop arriving within 1h** | Idle | `16.4 °C` (Target `17.0 °C`) | `16.0 °C` | **Defer ignition** (`16.4 > 15.5 °C`, 1 `Info`) |
| **Room already cold for future target** | Idle | `15.4 °C` (Target `17.0 °C`) | `16.0 °C` | **Starts normally** (`15.4 <= 15.5 °C`) |
| **Another floor keeps generator ON** | **Heating** | `16.4 °C` (Target `17.0 °C`) | `16.0 °C` or `Off` | **Starts normally** (stove already running) |
| **Schedule switches `Off` within 1h** | Idle | `16.4 °C` (Target `17.0 °C`) | `Off` | **Defer ignition** (`1 Info`) |
| **Manual override (`None`)** | Idle | Manually set `18.0 °C` | Any | **Starts normally** (user priority) |

---

### 3.6 Generator Lifecycle, Heat Dissipation & Manual Ignition Safety

* **Purpose:** protects hydronic hardware by estimating the real physical phase of the heat generator via Watt draw and a safety fallback timer.
* **Behavior:**
  * **Estimated lifecycle phases (`[SZH] Heat Generator`):** transitions cleanly across **`Off`**, **`Starting`**, **`Running`**, **`Dissipating Heat` (`STOPPING_COOLDOWN`)**, and **`Manual Override` (`MANUAL_OVERRIDE`)**.
  * **Post-shutdown heat dissipation (`cooldown_minutes`, default `60 min`):** once the last active zone hits target, the integration switches the generator `OFF` first and keeps the selected **Heat Dissipation Zone Valve** open under one unified rule:
    * **With Watt sensor configured:** waits `power_grace_seconds` (default `15 s`) and keeps the valve open while power stays above threshold. As soon as power drops below `power_threshold_watt`, **`cooldown_minutes` starts counting down** (`[SZH] Dissipation Timer`); if the stove runs a post-purge/cleaning fan spike above threshold before expiry, **the countdown resets** while staying in cooldown (preventing false `Manual Override` warnings and extra valve cycling) and restarts cleanly once Watts drop again. Once the full timer finishes below threshold, the safety valve closes.
    * **Without Watt sensor (or if the sensor goes `unavailable`):** **`cooldown_minutes`** starts immediately at generator shutdown (or when the sensor drops offline, emitting a `Warning`) and closes the valve upon expiry.
    * **Restart / reload resilience:** active cooldown timestamps are persisted on `[SZH] Heat Generator` (`RestoreEntity`) so an integration reload mid-cooldown resumes `STOPPING_COOLDOWN` instead of triggering false manual-ignition alerts.
  * **Manual ignition protection:** if the generator draws power above threshold while thermostats are idle, state shifts to **`MANUAL_OVERRIDE`**, a **`Warning`** is emitted, and the **Manual Ignition Safety Valve** opens until power drops back below threshold.
* **Where to configure:** generator switch & Watt sensor in **[Section 3 — Heat Generator & Watt Sensor](#3-heat-generator-and-watt-sensor)**; cooldown/safety options and valves in **[Section 4 — Plant Safety & Switch Protection](#4-plant-safety-and-switch-protection)**.

---

### 3.7 Sensor Fail-Safe & Home Assistant Repairs

* **Purpose:** prevents false alarms during Home Assistant startup and locks heating safely if critical room sensors or valve switches stop responding.
* **Behavior:**
  * Applies a startup grace window after boot so slower Wi-Fi/Zigbee integrations initialize cleanly.
  * Brief room temperature sensor `unavailable` glitches under **5 seconds** hold the last valid temperature temporarily so transient drops never bounce heating OFF and ON.
  * If any critical sensor or valve stays `unavailable` or `unknown` beyond **5 seconds**:
    * The affected zone clears its heat demand; if all demanding valves are unavailable, the generator is prevented from starting.
    * **`[SZH] Sensor Problem`** switches to **`Problem`**, listing affected entities.
    * A native issue opens automatically under **Settings → System → Repairs** and clears itself as soon as hardware recovers.
    * Full redacted JSON snapshots can be downloaded anytime via **Download diagnostics** on the Device page.

---

### 3.8 Activity Logbook (`SZH`) & Notification System

* **Purpose:** ensures transparent auditability and timely reminders for unresolved issues, using entity **Friendly Names** instead of raw `entity_id` strings.
* **Behavior:**
  * **Logbook (`SZH`):** preserves exact Home Assistant `Context` attribution so Activity details show whether a temperature sensor, window, user, or exclusive-control revert triggered each actuation.
  * **Configurable severity levels (`Off` → `Error` → `Warning` → `Info` → `Debug`):**
    * **`Error` (`🚨`):** unavailable sensors/switches (and recovery `✅ [OK]`).
    * **`Warning` (`⚠️`):** manual ignition detected, window opened during heating, fallback timer entered during cooldown.
    * **`Info` (`ℹ️`):** generator/valve transitions, mode/preset updates, lookahead deferrals, window cancellations/restorations.
    * **`Debug` (`🔧`):** full diagnostic details including exclusive-control switch reverts.
  * **Configurable repeat reminders:** periodically re-sends unresolved **`Error`** alerts (default `10 min`) and active **`Warning`** alerts (default `30 min`) until cleared (set either interval to `0` to disable that category).
  * **Automatic Companion App channels (`notify.mobile_app_*`):** when targeting a mobile device, the integration detects Android vs. iOS automatically and applies tailored channels, priorities, and stacking (`group: smart-zone-heating`), leaving non-mobile services such as `persistent_notification` untouched:
    | Event / Level | Android (`channel` / `importance`) | iOS (`interruption-level`) | Replacement Tag |
    | :--- | :--- | :--- | :--- |
    | **First `Error` (`🚨`)** | `SZH Error` · `importance: high` · `priority: high` · `ttl: 0` | `time-sensitive` *(breaks standard Focus/DND)* | `szh-error` |
    | **Repeated `Error` (`🚨`)** | `SZH Info` · `importance: default` | `active` *(standard default delivery)* | `szh-error-reminder` |
    | **`Recovery` (`✅`)** | `SZH Info` · `importance: default` | `active` *(standard default delivery)* | `szh-recovery` |
    | **`Warning` (`⚠️`)** | `SZH Warning` · `importance: default` | `active` *(standard default delivery)* | Per alert (`szh-window-*`, etc.) |
    | **`Info` (`ℹ️`)** | `SZH Info` · `importance: default` | `active` *(standard default delivery)* | — |
    | **`Debug` (`🔧`)** | `SZH Debug` · `importance: min` *(always silent)* | `passive` *(always silent)* | — |
* **Where to configure:** Gear Menu **[Section 5 — Notifications & Reminders](#5-notifications-and-reminders)** or Wizard Step 4.

```text
⚠️[SZH] - accensione manuale rilevata -> apertura sicurezza Piano 1
[WARN] Status: Sensore Consumo Stufa (W) -> on,
[WARN] Reason: accensione manuale rilevata -> apertura sicurezza Piano 1
[WARN] Value: 120W >= 10W
```

---

## 4. Installation & Upgrading

### Option 1: Via HACS (Recommended)
1. Open **HACS** → top-right menu → **Custom repositories**.
2. Add `https://github.com/pasmimmo/ha-smart-zone-heating` with category **Integration**.
3. Download **Smart Zone Heating** (requires **Home Assistant `>= 2026.12.2`**) and **restart Home Assistant**.

### Option 2: Manual Installation
1. Copy `custom_components/smart_zone_heating` into `/config/custom_components/smart_zone_heating`.
2. **Restart Home Assistant**.

> 🔄 **Upgrading from `v1.x` or `v2.0.x`:** on first restart after upgrading to `v2.1.0`, Home Assistant runs native ConfigEntry migration (`VERSION = 3`), automatically converting historical slots into **dynamic global presets (`1..10`)** while preserving every floor's custom names, distinct temperatures, `7×48` weekly timetables, and restored thermostat states with zero data loss.

---

## 5. Initial Setup Wizard

Go to **Settings → Devices & Services → Add Integration** and search for **Smart Zone Heating**:

### Wizard Step 1: System and Presets Setup
* **System name** (e.g., *Home Heating*), **Number of global presets** ($1 \dots 10$, default `3`), **Global Away temperature** (`16.0 °C`), and **Number of thermal zones** ($1 \dots 10$).
* **Cold / Hot tolerance (°C)** (`0.0`–`2.0 °C`, step `0.1`, default `0.3 °C`).
* **Enable automatic schedule** (initialized `07:00–22:00` primary preset / overnight last preset, customizable anytime in the sidebar panel).

### Wizard Step 1b: Global Presets Setup
Repeated for each requested preset ($1 \dots 10$):
* **Unique preset name** (e.g., *Comfort*, *Eco*, *Night*) and **Fixed target temperature (°C)**.

### Wizard Step 2: Zone Thermostat and Windows
Repeated for each floor/zone:
* **Zone name**, **Zone valve switch**, and **Room temperature sensor**.
* **Floor window sensors** (multi-select, optional) and **Open-window shutdown delay** (default `30 min`).

### Wizard Step 3: Heat Generator, Dissipation and Lifecycle
* Select the common **Heat Generator switch**, **Exclusive Switch Control**, **Residual Heat Dissipation** valve & fallback timer, optional **Watt sensor** threshold/grace delay, and **Manual Ignition Safety**.

### Wizard Step 4: Optional Notifications
* Optionally choose a `notify.*` service, severity threshold, and repeat intervals (or leave *Off* and configure later in the Gear Menu).

---

## 6. Device Page: Controls & Diagnostics

Under **Settings → Devices & Services → Smart Zone Heating**, the Device page cleanly exposes only daily **Controls** and read-only **Diagnostics**, keeping all setup options inside the Gear Menu:

### Daily Controls (`Controls`)
* **`[SZH] Thermostat <Zone>` (`climate`):** `Heat`/`Off` modes, all shared global presets + `Away`, and temporary `None` (`none`) override.
* **`[SZH] Enable Thermostats` (`switch`):** global master enable bidirectionally synced with zone thermostats.
* **`[SZH] Away Mode` (`switch`):** switches all zones to the global `Away` temperature.
* **`[SZH] Weekly Schedule` (`switch`):** enables/disables weekly timetables edited in the **Smart Zone Heating** sidebar panel.

### Live Diagnostics (`Diagnostics`)

| Entity | Type | Live Status Displayed |
| :--- | :--- | :--- |
| **`[SZH] System State`** | `sensor` | Human-readable system summary (*Idle*, *Heating*, *Cooldown*, *Manual Safety*, *Problem*). |
| **`[SZH] Sensor Problem`** | `binary_sensor` | `OK` when all devices report cleanly; `Problem` if any critical entity is unavailable. |
| **`[SZH] Dissipation Timer`** | `sensor` | Remaining minutes on the valve shutdown timer *(starts once power drops below threshold if Watt sensor enabled, otherwise at shutdown; visible when cooldown is enabled)*. |
| **`[SZH] Heat Generator`** | `sensor` | Live generator phase (`Off`, `Starting`, `Running`, `Dissipating Heat`, `Manual Override`, `ON`, `Unavailable`). |
| **`[SZH] Generator Power`** | `sensor` | Live electrical draw in **`W`** *(visible when Watt monitoring is enabled)*. |
| **`[SZH] Temperature <Zone>`** | `sensor` | Live room temperature in **`°C`** from the zone's active sensor. |
| **`[SZH] Valve <Zone>`** | `sensor` | Valve state (`ON` / `OFF` / `Unavailable`) plus forced-open reason in attributes. |
| **`[SZH] Manual Override Timer <Zone>`** | `sensor` | Remaining minutes on an active temporary manual setpoint (`0` when idle; *visible when duration `> 0`*). |
| **`[SZH] Windows <Zone>`** | `binary_sensor` | Aggregated per-floor window state (`Open`/`Closed`), remaining timer, and inhibition flag *(visible when sensors are assigned)*. |

---

## 7. System Configuration (Gear Menu — 5 Sections)

Click **Configure** (gear icon) on the Device page for one-click access to all 5 thematic sections (applied immediately without re-adding the integration):

### 1. General Settings and Global Presets
Section 1 opens a clean submenu covering system-wide settings:

#### 1a. System, Tolerances, Away and Lookahead
* **System name** (`system_name`): updates Device & ConfigEntry name.
* **Global Away temperature (°C)** (`temp_away`): shared Away setpoint across all zones.
* **Cold / Hot tolerance (°C)** (`cold_tolerance`, `hot_tolerance`): thermal turn-on/turn-off margins.
* **Enable Lookahead Management (next hour)** (`lookahead_enabled`): toggles the 1-hour guard described in [3.5](#35-lookahead-management-1-hour-horizon).
* **Temporary manual override duration (minutes)** (`manual_override_minutes`, default `180 min`): how long manual temperature adjustments remain active before automatically returning to the scheduled preset (`0` = ends at next schedule transition).

#### 1b. Global Presets Management (1–10)
Manage shared presets dynamically across the entire system: pick an existing preset to update its **name** and **fixed temperature**, add a new preset (**`➕ Add new preset`**, up to `10`), or remove one (**`🗑️ Remove a preset`**, keeping at least `1`; any weekly calendar cells using the removed preset switch automatically to `Off`).

### 2. Zones, Floors and Windows
Pick an existing floor to edit, or select **`➕ Add new floor / zone`** / **`🗑️ Remove a floor / zone`** (automatically cleans up removed entities and rebinds cooldown/safety valves):
* **Zone Hardware:** floor name, valve switch, and room temperature sensor (automatically excluding `[SZH]` mirror sensors).
* **Floor Schedule:** per-floor toggle to enable/disable automatic weekly presets (assign presets to hours from the sidebar panel).
* **Window Group:** enable toggle, multi-select `binary_sensor` entities, and active-heating shutdown delay.

### 3. Heat Generator and Watt Sensor
* **Common heat generator switch** (`heater_entity`): relay / dry-contact switch controlling the generator.
* **Enable generator monitoring via Watts** (`use_power_sensor`): toggles Watt lifecycle estimation.
* **Generator power sensor (Watts)** (`power_sensor`): Watt sensor *(required when Watt monitoring is enabled)*.
* **Operating threshold (W)** (`power_threshold_watt`, default `10 W`) & **Stabilization delay (s)** (`power_grace_seconds`, default `15 s`).

### 4. Plant Safety and Switch Protection
* **Residual heat dissipation** (`cooldown_enabled`), **Dissipation valve** (`cooldown_zone_id`), and **Valve shutdown timer (minutes)** (`cooldown_minutes`, default `60 min` — starts once power drops below threshold when Watt monitoring is active, or immediately at generator shutdown otherwise).
* **Manual ignition detection** (`manual_safety_enabled`) & **Manual safety valve** (`manual_safety_zone_id`) *(requires Watt monitoring enabled in Section 3)*.
* **Exclusive switch control** (`exclusive_control`): hides physical switches and reverts unauthorized manual toggles.

### 5. Notifications and Reminders
* **Notification service (`notify.*`)** (`notify_service`) and **Minimum alert level** (`notify_level`: `Off`, `Error`, `Warning`, `Info`, `Debug`).
* **Repeat alerts until resolved** (`notify_repeat_enabled`) with independent **Error** (`default 10 min`) and **Warning** (`default 30 min`) intervals.

---

## 8. Local Development & Testing

The isolated [`.dev-tools/`](../.dev-tools/README.md) folder *(excluded from HACS end-user installs)* provides a Dockerized **Home Assistant 2026.12.2** (Python 3.14) test and sandbox suite:

```powershell
# Compile check, Ruff lint, and full end-to-end test suite
docker compose -f .dev-tools/docker-compose.test.yml run --rm test-runner

# Live Home Assistant sandbox at http://localhost:8123
docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox up -d ha-sandbox
docker restart ha-smart-zone-test
docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox down
```
