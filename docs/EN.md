# 🇬🇧 Smart Zone Heating — Complete Documentation (English)

**[⬅️ Back to Main README](../README.md)** | **[🇮🇹 Leggi in Italiano](IT.md)**

---

## 📑 Table of Contents

1. [Overview & Real-World Use Case](#-1-overview--real-world-use-case)
2. [How the Internal State Machine & Generator Lifecycle Work](#-2-how-the-internal-state-machine--generator-lifecycle-work)
3. [Installation (HACS / Marketplace & Manual)](#-3-installation-hacs--marketplace--manual)
4. [Initial Setup Wizard](#-4-initial-setup-wizard)
5. [Device Page Guide (`Controls` & `Diagnostics`)](#-5-device-page-guide-controls--diagnostics)
6. [System Configuration (Gear Menu `Configure` — 5 Sections)](#-6-system-configuration-gear-menu-configure--5-sections)
7. [Exclusive Switch Control](#-7-exclusive-switch-control)
8. [Activity Logbook & Notification System](#-8-activity-logbook--notification-system)
9. [Local Development, Editing & Testing](#-9-local-development-editing--testing)

---

## 💡 1. Overview & Real-World Use Case

**Smart Zone Heating** (`smart_zone_heating`) is a custom integration for **Home Assistant** designed to orchestrate multi-zone heating systems ($1 \dots 10$ independent thermal zones or floors) equipped with **motorized zone valves** and a common **Heat Generator** controlled via a dry-contact / relay switch (pellet hydro-stoves, wood thermo-stoves, biomass boilers, traditional boilers, heat pumps).

### Why Standard Home Assistant Thermostats Are Not Enough
When using a heat generator with **thermal inertia** (such as a hydro-stove or boiler with post-circulation):
1. Once all rooms reach target temperature and the relay switch turns off the generator, the generator does not stop producing heat immediately—it takes several minutes to extinguish the flame and cool down the heat exchanger.
2. If all zone valves closed immediately upon reaching target temperature, the circulation pump would push against a closed hydraulic circuit, causing **overheating and safety lockouts**.
3. Similarly, if someone turns on the heat generator **manually from its physical control panel** while Home Assistant thermostats are idle, a safety mechanism must detect the electrical power draw (in Watts) and immediately open a relief zone valve.

**Smart Zone Heating** solves all of this natively inside **a single Home Assistant Device**, with hydraulically safe actuation ordering and standardized **`[SZH]`** entity prefixes.

---

## ⚙️ 2. How the Internal State Machine & Generator Lifecycle Work

The integration continuously evaluates all zones, window groups, and the heat generator across the operating phases displayed in **`[SZH] Stato Sistema`** and estimates the generator lifecycle in [`generator_lifecycle.py`](../custom_components/smart_zone_heating/generator_lifecycle.py) (`OFF`, `STARTING`, `RUNNING`, `STOPPING_COOLDOWN`, `MANUAL_OVERRIDE`).

### System Architecture (Mermaid)

```mermaid
flowchart LR
    subgraph IN["1. Inputs & Sensors"]
        T["Zone Temperature Sensors 1..N"]
        W["Per-Floor Window Sensor Groups"]
        P["Generator Power Sensor (W)"]
        S["Weekly 7x48 Schedule / Card Target"]
    end

    subgraph CORE["2. Smart Zone Heating Coordinator"]
        TH["Cold / Hot Tolerance Control"]
        WIN["Immediate Inhibition or Window Timer"]
        FS["Sensor Fail-Safe & HA Repairs (5s)"]
        LC["Generator Lifecycle & Hydraulic Ordering"]
    end

    subgraph OUT["3. Actuators, UI & Alerts"]
        VZ["Zone Valve Switches 1..N"]
        HG["Common Heat Generator Switch"]
        UI["Weekly Panel/Card, Thermostats & Diagnostics"]
        LOG["SZH Logbook & Notifications (Error/Warn/Info/Debug)"]
    end

    T --> TH
    S --> TH
    W --> WIN
    T --> FS
    P --> LC
    TH --> LC
    WIN --> TH
    FS --> LC
    LC --> VZ
    LC --> HG
    CORE --> UI
    CORE --> LOG
```

### Lookahead Management (Next Hour — Next 2 Schedule Cells)

Enabled or disabled via a dedicated toggle in **Section 1 of the Gear Menu (`Configure`)** (`Enable Lookahead Management`, enabled by default), with zero extra tuning parameters. Before cold-starting an idle zone, it checks the **next hour (`<= 60 minutes` — next 2 half-hour cells in the weekly matrix)** to avoid starting the boiler/stove right before an upcoming drop or shutdown:

1. **When it triggers (only before cold-starting an idle zone, outside manual `PRESET_NONE` override):**
   * If **`Off`** arrives within the next hour, ignition is skipped.
   * If the schedule shifts to a colder target within the next hour (e.g. `17.0 °C -> 16.0 °C`), it compares the current room temperature against the future target threshold (`future_target − cold_tolerance`): e.g. with `current_temp = 16.4 °C`, `current_target = 17.0 °C`, `cold_tolerance = 0.5 °C`, and `future_target = 16.0 °C`, since `16.4 > (16.0 − 0.5 = 15.5)`, startup is **skipped**. If the room had instead cooled to `15.4 °C`, it starts normally.
2. **Core exception — Generator already active for another floor:** if another floor already demands active heating in this cycle, **Lookahead Management is ignored** (no new generator cold-start is incurred) and the zone starts immediately.
3. **Anti-spam `INFO` alert & unchanged window rules:** logs a single `ℹ️ [INFO]` Logbook/notification message when entering skip (`"ignition skipped, lookahead: next hour target 16.0 (current temp 16.4)"`); never interrupts already running cycles and keeps all open-window rules unchanged.

```mermaid
flowchart TD
    Start(["Idle HEAT zone (no open window)"]) --> Th{"T <= current_target - cold_tol?"}
    Th -- No --> Idle["Stay idle"]
    Th -- Yes --> Guard{"Lookahead enabled & NO manual override?"}
    Guard -- No --> Fire["Start heating normally"]
    Guard -- Yes --> StoveOn{"Generator already ON for another floor?"}
    StoveOn -- Yes --> Fire
    StoveOn -- No --> Next1h["Inspect next 2 cells (<= 60 min)"]
    Next1h --> OffCheck{"Off arrives in next hour?"}
    OffCheck -- Yes --> Skip["Skip ignition + 1 INFO alert"]
    OffCheck -- No --> ColderCheck{"Future target < current & T > future_target - cold_tol?"}
    ColderCheck -- Yes --> Skip
    ColderCheck -- No --> Fire
```

| Scenario (`cold_tolerance = 0.5 °C`) | Floor 1 | Floor 2 (evaluated zone) | Next 2 cells Floor 2 (`1h`) | Floor 2 Outcome |
| :--- | :--- | :--- | :--- | :--- |
| **Skip before mild drop** | `21.0 °C` (OFF) | `16.4 °C` (Target `17.0 °C`) | `16.0 °C` | **Skip + Info** (`16.4 > 15.5 °C`) |
| **Room cold below future target** | `21.0 °C` (OFF) | `15.4 °C` (Target `17.0 °C`) | `16.0 °C` | **Starts** (`15.4 <= 15.5 °C`) |
| **Generator already active for Floor 1** | `19.0 °C` (**ON**) | `16.4 °C` (Target `17.0 °C`) | `16.0 °C` or `Off` | **Starts** (stove already ON) |
| **`Off` within next hour (`<= 60m`)** | `21.0 °C` (OFF) | `16.4 °C` (Target `17.0 °C`) | `Off` | **Skip + Info** (`next hour Off`) |
| **Manual override (`PRESET_NONE`)** | `21.0 °C` (OFF) | `16.4 °C` -> set `18.0 °C` | `16.0 °C` or `Off` | **Starts** (manual wins) |

### State Machine (Lifecycle & Windows)

```mermaid
stateDiagram-v2
    [*] --> OFF

    state "OFF - Idle / Shutdown" as OFF
    state "WINDOW_PAUSE - Window Inhibited" as WINDOW_PAUSE
    state "STARTING - Heating Requested (waiting Watt)" as STARTING
    state "RUNNING - Active Heating" as RUNNING
    state "STOPPING_COOLDOWN - Heat Dissipation" as COOLDOWN
    state "MANUAL_OVERRIDE - Manual Ignition (Warning)" as MANUAL

    OFF --> STARTING: Heat demand (T <= Target - Cold tolerance) with Watt monitoring
    OFF --> RUNNING: Heat demand without Watt sensor or Watt >= threshold
    STARTING --> RUNNING: Power >= Watt threshold
    OFF --> MANUAL: Thermostats idle and Watt >= threshold (opens safety valve)
    MANUAL --> RUNNING: Zone thermostat requests heat
    MANUAL --> OFF: Power < Watt threshold

    OFF --> WINDOW_PAUSE: Window opens while idle (HVAC -> OFF)
    WINDOW_PAUSE --> OFF: All windows closed (auto-restore HEAT)

    RUNNING --> COOLDOWN: All zones >= Target + Hot tolerance (Heater OFF before valves)
    STARTING --> COOLDOWN: Zones satisfied or stopped
    RUNNING --> OFF: Zones satisfied with cooldown disabled

    COOLDOWN --> OFF: Power < threshold after grace or fallback timer expired
    COOLDOWN --> RUNNING: New heat demand resumes heating
```

### Runtime Sequence (Hydraulic Priority, Windows & Dissipation)

```mermaid
sequenceDiagram
    autonumber
    participant Sensors as Temp & Window Sensors
    participant SZH as SZH Coordinator
    participant Valves as Zone Valve Switches
    participant Gen as Heater & Watt Sensor
    participant Notif as Logbook & Notifications

    Note over Sensors,Notif: 1. Heating Startup (Hydraulic Priority)
    Sensors->>SZH: Temp <= Target - Cold Tolerance
    SZH->>Valves: turn_on Zone Valve (BEFORE heater)
    Valves-->>SZH: Valve confirmed ON & available
    SZH->>Gen: turn_on Common Heat Generator
    SZH->>Notif: SZH Logbook + INFO notification
    Gen-->>SZH: Power >= Watt threshold (RUNNING phase)

    Note over Sensors,Notif: 2. Window Opened During Active Heating
    Sensors->>SZH: Window binary_sensor -> ON
    SZH->>Notif: WARNING alert + start delay timer (default 30 min)
    alt All windows closed before expiry
        Sensors->>SZH: All floor windows -> OFF
        SZH->>Notif: Cancel shutdown timer (INFO)
    else Timer expires with window still open
        SZH->>Notif: Thermostat OFF + WARNING notification
        SZH->>Gen: turn_off Heat Generator
        SZH->>Valves: turn_off Zone Valve
    end

    Note over Sensors,Notif: 3. Target Reached & Heat Dissipation
    Sensors->>SZH: Temp >= Target + Hot Tolerance
    SZH->>Gen: turn_off Heat Generator (BEFORE closing valves)
    SZH->>Valves: Keep or open Cooldown Zone Valve
    SZH->>Notif: Cooldown started (INFO)
    alt Power < Watt threshold after stabilization grace
        Gen-->>SZH: Power below threshold (shutdown complete)
    else Watt sensor unavailable or fallback timer expires
        SZH->>SZH: Cooldown fallback timer expired
    end
    SZH->>Valves: turn_off Cooldown Zone Valve
    SZH->>Notif: Cooldown finished (INFO)
```

### Phase A — Active Heating
* Each zone compares its room temperature sensor against its target temperature using separate **Cold tolerance** and **Hot tolerance** thresholds:
  * **Heat demand ON:** when $T_{\text{current}} \le T_{\text{target}} - \text{Cold tolerance}$ (or strictly $< T_{\text{target}}$ when both tolerances are `0.0 °C`).
  * **Heat demand OFF:** when $T_{\text{current}} \ge T_{\text{target}} + \text{Hot tolerance}$.
* When **at least one zone** demands heat:
  1. Required zone valves are opened **first**.
  2. Only if at least one demanding zone valve is available does the integration turn `ON` the common **Heat Generator** switch.

### Phase B — Residual Heat Dissipation / Cooldown
* As soon as **all zones** are satisfied (transition from *at least one active zone* to *no active zones*):
  1. The **Heat Generator** switch turns `OFF` **before** closing any zone valves.
  2. If **Residual Heat Dissipation (`cooldown_enabled`)** is enabled, the integration keeps the designated **Heat Dissipation Zone Valve** open to circulate and dissipate residual hot water.
  3. **How does it decide when to close the dissipation valve?**
     * **Generator Lifecycle via Watt Monitoring (Primary):** after an initial stabilization delay (`power_grace_seconds`, default `15 s`), the valve remains open as long as generator power consumption is $\ge$ **Operating Threshold in Watts** (e.g., `10 W`). As soon as power drops below the threshold ($< 10\text{ W}$), the generator has completed its shutdown cycle and the valve closes immediately.
     * **Closing Timer / Fallback:** if Watt monitoring is disabled—or if the smart plug becomes `unavailable` during cooldown—the valve remains open for the configured **Closing Timer (minutes)** (default `60 min`, visible via **`[SZH] Timer Smaltimento`**) and then closes safely.

### Phase C — Manual Ignition Safety
* If no zone is calling for heat and the system is not in cooldown, but the Watt sensor detects power consumption $\ge$ **Operating Threshold in Watts** (e.g., someone turned on the stove manually from its physical panel):
  * The generator lifecycle transitions to `MANUAL_OVERRIDE`, the integration automatically opens the **Manual Ignition Safety Valve**, and sends a **Warning** notification.
  * Once power drops back below the threshold, the valve closes.

### Phase D — Sensor Fail-Safe
* If a zone's temperature sensor or valve switch becomes `unavailable` or `unknown` for more than 5 seconds (after the startup grace period), that zone safely stops requesting heat, the **`[SZH] Problema Sensori`** binary sensor turns ON (`Problem`), and an **Error** notification is sent.

---

## 🛠️ 3. Installation (HACS / Marketplace & Manual)

### Option 1: Via HACS or Home Assistant Marketplace (Recommended)
1. Open **HACS** (or **Settings $\rightarrow$ Marketplace** in Home Assistant 2026.11+).
2. Click the 3 dots in the top-right corner $\rightarrow$ **Custom repositories**.
3. Enter `https://github.com/pasmimmo/ha-smart-zone-heating` and select **Integration**.
4. Download **Smart Zone Heating** and **restart Home Assistant**.

### Option 2: Manual Installation
1. Copy the `custom_components/smart_zone_heating` folder into `/config/custom_components/smart_zone_heating` of your Home Assistant instance.
2. **Restart Home Assistant**.

> 🔄 **Upgrading from `v1.0.x` / `v1.1.x` / `v1.2.x`:** on first restart after upgrading to `v2.0.0`, Home Assistant automatically runs native ConfigEntry migration (`VERSION = 2`), converting `hysteresis`, `Day`/`Night`/`Morning..Night` labels, and legacy slot times into canonical `slot_1..4` settings with **Lookahead Management** enabled and purging obsolete `number`/`select`/`time` entities without data loss.

---

## 🧙‍♂️ 4. Initial Setup Wizard

Go to **Settings $\rightarrow$ Devices & Services $\rightarrow$ Add Integration** and search for **Smart Zone Heating**:

### Wizard Step 1: Thermostats and Zones Setup
* **System name** (e.g., *Home Heating*).
* **Number of thermal zones** ($1 \dots 10$).
* **Cold tolerance (°C)** and **Hot tolerance (°C)** (`0.0 °C`–`2.0 °C`, step `0.1 °C`, default `0.3 °C`).
* **Enable automatic schedule** (initialized with default slots `07:00`, `13:00`, `18:00`, `22:00`, customizable visually later in the **Smart Zone Heating** sidebar panel).

### Wizard Step 2: Zone Thermostat and Windows
Repeated for each zone ($1 \dots N$):
* **Zone name** (e.g., *Floor 1*, *Floor 2*, *Living Area*).
* **Zone valve switch** (`switch.*` controlling the motorized valve).
* **Room temperature sensor** (`sensor.*` or `input_number.*` reading room temperature).
* **Fixed preset temperatures (°C)** for **Slot 1..4** and **Away**.
* **Floor window sensors group** (optional multi-select `binary_sensor`) and **Open window shutdown delay** (default `30 min`).

### Wizard Step 3: Heat Generator, Dissipation and Lifecycle
* Configure the common heat generator switch, exclusive switch control, heat dissipation zone & fallback timer, optional Watt power sensor, and manual ignition safety.

### Wizard Step 4: Optional Notifications
* Optionally choose a `notify.*` service and minimum severity level (or submit right away with *Off* and configure later via the Gear menu).

---

## 📱 5. Device Page Guide (`Controls` & `Diagnostics`)

Under **Settings $\rightarrow$ Devices & Services $\rightarrow$ Smart Zone Heating**, the Device page stays intentionally clean: all entities use the **`[SZH]`** prefix and appear only under **`Controls`** (daily operation) and **`Diagnostics`** (live read-only status), while **all configuration settings live inside the `Configure` gear menu**.

### 🎛️ `Controls` (Daily Use)
1. **`[SZH] Termostato <Zone>` (`climate`)** *(top items)*
   * Native Home Assistant thermostat for each zone with `Heat` / `Off` modes, 4 customizable named schedule presets (**Slot 1..4**) + **Away**, and temporary manual override (**None** / `none`) until the next schedule transition.
2. **`[SZH] Attiva Termostati` (`switch`)** *(Enable Thermostats)*
   * Master switch bidirectionally synced with zone thermostats.
3. **`[SZH] Fuori Casa` (`switch`)** *(Away Mode)*
   * One-click global **Away** mode across all zones.
4. **`[SZH] Weekly Schedule` / `[SZH] Programmazione Oraria` (`switch`)**
   * Enables or disables automatic schedule switching. Open the **Smart Zone Heating** sidebar panel for a two-tab workspace:
     * **`Overview` tab:** live heat generator phase & Watt draw, quick toggle pills (*Enable Thermostats*, *Away Mode*, *Weekly Schedule*), unavailable sensor alerts, and interactive per-floor cards (`+/- 0.5°C`, preset chips, `HEAT/OFF`, valve state, and window status).
     * **`Schedule` tab:** interactive visual **Hours × Days** timetable (`30-min` blocks per floor with `Slot 1..4`, `Away`, and `Off` brushes), also embeddable on any dashboard via the auto-registered **`custom:szh-schedule-card`** *(supports optional `view: overview` mode)*.

---

### 🩺 `Diagnostics` (At-a-Glance Live Status)

| Entity | Type | Live Information Displayed |
| :--- | :--- | :--- |
| **`[SZH] Stato Sistema`** | `sensor` | Current operating phase (*Idle*, *Heating*, *Cooldown Watt/Timer*, *Manual Safety*). |
| **`[SZH] Problema Sensori`** | `binary_sensor` | `OK` when all entities are healthy; `Problem` if any switch/sensor is `unavailable` (listed in attributes). |
| **`[SZH] Timer Smaltimento`** | `sensor` | Remaining minutes of the cooldown timer *(shown when heat dissipation is enabled)*. |
| **`[SZH] Heat Generator`** | `sensor` | Live heat generator state (`SensorDeviceClass.ENUM` localized EN/IT: `Off`, `Starting`, `Running`, `Dissipating Heat`, `Manual Override`, `ON`, `Unavailable`). |
| **`[SZH] Generator Power`** | `sensor` | Live power draw in **`W`** from the selected power sensor *(shown when Watt monitoring is enabled)*. |
| **`[SZH] Temperature <Zone>`** | `sensor` | Live room temperature in **`°C`** from the sensor currently selected for each zone. |
| **`[SZH] Valve <Zone>`** | `sensor` | Live zone valve state (`SensorDeviceClass.ENUM` localized EN/IT: **`ON`** / **`OFF`** / **`Unavailable`**) + forced-open reason in attributes. |
| **`[SZH] Windows <Zone>`** | `binary_sensor` | Aggregated window group state per floor (`Open`/`Closed`, visible when window sensors are configured) + inhibition and remaining countdown attributes. |

> 💡 **Diagnostics & Repairs:** You can download a redacted JSON snapshot anytime from the Device page (*Download diagnostics*), and critical unavailable entities past the 5s debounce window automatically surface an issue under **Settings → System → Repairs** until restored.

---

## ⚙️ 6. System Configuration (Gear Menu `Configure` — 5 Sections)

Clicking the **gear icon (`Configure`)** on the Device page opens a direct **5-section thematic menu** with one-click access to every setting:

### 1. System, Tolerances and Schedule Slots
* **System name** (`system_name`): updates the Device and ConfigEntry title in Home Assistant.
* **Cold tolerance (°C)** (`cold_tolerance`, `0.0`–`2.0 °C`, step `0.1`, default `0.3 °C`): margin below target before starting heat demand.
* **Hot tolerance (°C)** (`hot_tolerance`, `0.0`–`2.0 °C`, step `0.1`, default `0.3 °C`): margin above target before stopping heat demand.
* **Enable Lookahead Management (next hour)** (`lookahead_enabled`, enabled by default): before cold-starting an idle zone, checks the **next 2 weekly cells (`<= 60 minutes`)** and skips ignition (emitting 1 `Info` alert) if `Off` arrives or `current_temp > (future_target - cold_tolerance)`. **Ignored when the generator is already active for another floor**, never cuts off an already running cycle, and leaves open-window rules untouched.
* **Slot 1..4 name (optional)** (`slot_1_name`..`slot_4_name`): optional custom preset labels shown on thermostats and in the Weekly Schedule grid (leave blank to restore default `Fascia 1..4`).

### 2. Zones, Floors, Presets and Windows
Pick the floor/zone to edit, or select **`➕ Add new floor / zone`** / **`🗑️ Remove a floor / zone`** (with automatic Entity Registry cleanup and cooldown/safety valve rebinding):
* **Zone Hardware:** **Floor / zone name**, **Zone valve switch**, and **Room temperature sensor** (automatically excludes SZH's own diagnostic mirror sensors).
* **Schedule & Fixed Presets:** per-floor schedule toggle and fixed preset temperatures (`Slot 1..4` + `Away`) shared with both thermostat presets and the visual Weekly Schedule panel/card.
* **Window Sensor Group:** window monitoring toggle, multi-select `binary_sensor` entities, and **open-window shutdown delay while heating** (default `30 min`).

### 3. Heat Generator and Watt Sensor
* **Common heat generator switch** (`heater_entity`): selects the dry-contact / relay switch controlling the heat generator.
* **Enable generator monitoring via Watts** (`use_power_sensor`): toggles generator lifecycle estimation (`OFF`, `STARTING`, `RUNNING`, `STOPPING_COOLDOWN`, `MANUAL_OVERRIDE`).
* **Generator power sensor (Watts)** (`power_sensor`): smart plug or electrical power sensor in Watts (required when Watt monitoring is enabled).
* **Operating threshold in Watts** (`power_threshold_watt`, default `10 W`): threshold above which the generator is considered active.
* **Reading stabilization delay (seconds)** (`power_grace_seconds`, default `15 s`): stabilization delay after shutdown before evaluating Watts.

### 4. Plant Safety and Switch Protection
* **Enable residual heat dissipation** (`cooldown_enabled`): keeps a zone valve open after generator shutdown to dissipate residual heat.
* **Heat dissipation zone valve** (`cooldown_zone_id`): zone valve to keep open during cooldown.
* **Closing / fallback timer (minutes)** (`cooldown_minutes`, default `60 min`): maximum valve duration (acts as a safety fallback when Watt monitoring is enabled).
* **Enable manual ignition detection** (`manual_safety_enabled`): opens a safety valve and sends a `Warning` when Watts exceed the threshold while thermostats are idle (**requires active Watt monitoring in Section 3**).
* **Manual ignition safety valve** (`manual_safety_zone_id`): zone valve to open when manual ignition is detected (can match or differ from the cooldown valve).
* **Exclusive switch control** (`exclusive_control`): hides managed physical switches and immediately reverts unauthorized manual toggles.

### 5. Notifications and Reminders
* **Notification service (`notify.*`)** (`notify_service`): selects target service (e.g. mobile app or `notify.persistent_notification`), or `Off / None`.
* **Minimum notification level** (`notify_level`): **Disabled (`Off`)**, **Errors Only (`Error`)**, **Warnings + Errors**, **Info + Warnings + Errors** (heater/valve/mode/slot/window events), or **All Events (`Debug`)**.
* **Repeat alerts until resolved** (`notify_repeat_enabled`, enabled by default): periodically re-sends active critical notifications until resolved.
  * **Error / Problem repeat interval (minutes)** (`notify_error_repeat_minutes`, default `10 min`, `0` = off): repeats `🚨 [ERROR]` notifications while sensors/valves remain unavailable (`[SZH] Problema Sensori` active).
  * **Warning repeat interval (minutes)** (`notify_warning_repeat_minutes`, default `30 min`, `0` = off): repeats `⚠️ [WARN]` notifications while manual ignition safety, fallback cooldown, or window-paused heating stays active.

---

## 🔒 7. Exclusive Switch Control

* **Enabled (`ON`):** physical switches (generator + zone valves) are automatically hidden from Home Assistant dashboards (`hidden_by: integration`) and any manual toggle that conflicts with the integration's state is immediately reverted and logged. When the integration is uninstalled or Exclusive Control is disabled, all physical switches are automatically unhidden and released.
* **Disabled (`OFF`):** physical switches remain visible and the integration operates in *edge-triggered* mode, only sending commands when the calculated state changes.

---

## 📜 8. Activity Logbook & Notification System

Every event uses the entity's **Friendly Name** across both the **Home Assistant Logbook (`SZH`)** and **Notifications**:

* **Entity Logbook / History:**
  * `SZH: Valvola Zona Piano 1 -> on, Termostato Piano 1 (18.5<21.0)`
  * `SZH: Valvola Zona Piano 2 -> off, nessuna richiesta (21.5>=19.5)`
  * `SZH: Valvola Zona Piano 1 -> on, smaltimento calore (85W>=10W)`
  * `SZH: Stufa (Contatto Pulito) -> off, ripristino stato (controllo esclusivo)`
* **Notifications (`Error` / `Warning` / `Info` / `Debug`):**
  Structured with clear `Status:`, `Reason:`, and `Value:` lines:
  ```text
  ℹ️[SZH] - nessuna richiesta
  [DEBUG] Status: Valvola Zona Piano 2 -> off,
  [DEBUG] Reason: nessuna richiesta
  [DEBUG] Value: 21.5>=19.5
  ```

---

## 💻 9. Local Development, Editing & Testing

The isolated [`.dev-tools/`](../.dev-tools/README.md) directory in the repository *(ignored by HACS during end-user installation, as HACS only downloads `custom_components/smart_zone_heating`)* provides a full Dockerized test and sandbox environment running **Home Assistant 2026.12.2** (Python 3.14).

### A. Run Automated Tests & Linter (`pytest` + `ruff`)
```powershell
docker compose -f .dev-tools/docker-compose.test.yml run --rm test-runner
```

### B. Launch Live Home Assistant Instance in Browser (`http://localhost:8123`)
1. Start the sandbox container:
   ```powershell
   docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox up -d ha-sandbox
   ```
2. Open **`http://localhost:8123`** in Chrome.
3. Edit any file under `custom_components/smart_zone_heating/` and reload immediately with:
   ```powershell
   docker restart ha-smart-zone-test
   ```
4. Stop the sandbox when finished:
   ```powershell
   docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox down
   ```
