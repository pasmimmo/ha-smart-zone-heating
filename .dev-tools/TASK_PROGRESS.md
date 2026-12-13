# Task Progress & Architectural Tracking (`develop` — v1.2.0)

## 🎯 Obiettivo Generale
Evoluzione a v1.2.0 su `develop`: programmazione oraria a **4 fasce personalizzabili e parzializzabili (`Fascia 1..4`)** gestita da Wizard e menu Ingranaggio (`OptionsFlow`), **preset fissi** con override temporaneo (`PRESET_NONE`), nuovo livello di notifica **`Info`**, **gruppi sensori finestre per piano** con inibizione immediata / spegnimento temporizzato (`30 min` configurabile), e suite di test containerizzata su **Home Assistant 2026.12.2**.

---

## ✅ Stato Avanzamento (Completato)
- [x] **Step 1 — Costanti, Modelli e Retrocompatibilità (`const.py`, `models.py`)**
- [x] **Step 2 — 4 Fasce con Nomi Personalizzabili (`Fascia 1..4`) e Controlli Puliti (`coordinator.py`, `climate.py`, `switch.py`)**
- [x] **Step 3 — Preset Fissi / `PRESET_NONE` & Livello Notifica `Info` (`climate.py`, `notifier.py`, `switch_controller.py`, `generator_lifecycle.py`)**
- [x] **Step 4 — Gruppi Sensori Finestre per Piano & Inibizione/Timer HVAC (`coordinator.py`, `binary_sensor.py`, `sensor.py`)**
- [x] **Step 5 — Wizard, Menu Multi-Sezione `OptionsFlow`, Traduzioni (`config_flow.py`, `strings.json`, `translations/*.json`)**
- [x] **Step 6 — Fix switch simulati sandbox (`configuration.yaml`), aggiornamento Docker/pytest a HA `2026.12.2` e Quality Gate (`py_compile` + `ruff` + `pytest`)**

---

## 📋 Decisioni Architetturali Chiave (v1.2.0)

### 1. 4 Fasce Personalizzabili (`Fascia 1..4`) Solo in Wizard & Ingranaggio
- Identificativi canonici `slot_1`..`slot_4` con **nome personalizzato**, flag di abilitazione e orario di inizio configurabili in Wizard e `OptionsFlow` -> *Fasce Orarie* (con validazione nomi univoci e non riservati).
- In `Controlli` sul Dispositivo resta esclusivamente lo switch generale **`[SZH] Programmazione Oraria`** (rimossi switch/orari per singola fascia).
- In **Impostazioni Avanzate -> Zone / Piani**, ogni piano ha i propri interruttori `zone_schedule_enabled`, `slot_1..4_enabled` e le 5 temperature fisse dei preset.
- Risoluzione automatica `resolve_preset_key()` + retrocompatibilità per `day_start_time` / `temp_day` e `morning`/`afternoon`/`evening`/`night`.

### 2. Preset Fissi e Override Temporaneo (`PRESET_NONE`)
- Modificare la temperatura dalla card del termostato (`async_set_temperature`) imposta solo `target_temp` e porta `preset_mode` a `PRESET_NONE` (`Nessuno` / `None`), lasciando intatte le temperature fisse dei preset.
- Al successivo cambio fascia oraria (o scegliendo un preset / attivando-disattivando `Fuori Casa`), la temperatura torna al valore fisso del preset.
- Rimossi anche i warning di deprecazione `ClimateEntity` (`_attr_native_temperature_unit`, `native_current_temperature`, `native_target_temperature`) su HA `2026.12.2`.

### 3. Livello Notifiche `Info`
- Scala completa: `off` (0) < `debug` (1, `🔧 [DEBUG]`) < `info` (2, `ℹ️ [INFO]`) < `warning` (3, `⚠️ [WARN]`) < `error`/`recovery` (4, `🚨 [ERROR]` / `✅ [OK]`).

### 4. Gruppi Sensori Finestre per Piano & Fix Sandbox
- Ogni zona supporta selezione multipla `binary_sensor` + `window_enabled` + `window_delay_minutes` (default `30 min`) + diagnostica dinamica `[SZH] Finestre <Zona>`.
- Fix `.dev-tools/sandbox/config/configuration.yaml`: i 3 switch simulati ora sono collegati a `input_boolean` con `initial: false` e `state:` template, così partono subito in `off` (non più `unknown`, che bloccava le valvole in avvio!).

### 5. Tolleranza Freddo / Caldo (`cold_tolerance` / `hot_tolerance`)
- Sostituite le vecchie impostazioni con due soglie indipendenti (`0.0..2.0 °C`, passo `0.1 °C`, default `0.3 °C`) configurabili nel menu Ingranaggio (`1. Generale, Tolleranze e Controllo Esclusivo`):
  - `cold_tolerance`: avvia richiesta calore a $T \le T_{\text{target}} - \text{cold\_tolerance}$ (o $T < T_{\text{target}}$ se entrambe `0.0 °C`).
  - `hot_tolerance`: spegne richiesta calore a $T \ge T_{\text{target}} + \text{hot\_tolerance}$.
- Migrazione retrocompatibile da eventuali `entry.data["hysteresis"]`.

### 6. Consolidamento `Configurazione` nell'Ingranaggio & Refactor Architetturale
- Spostate tutte le entità `EntityCategory.CONFIG` (`Tolleranza Freddo/Caldo`, `Sensore <Zona>`, `Notifiche`, `Notifiche: Livello`) dentro il menu Ingranaggio (`OptionsFlow`) riorganizzato in **6 sezioni dirette** (`general_settings`, `generator_cooldown`, `power_and_safety`, `schedule_slots`, `zones_select`, `notifications`).
- Rimossi `number.py`, `select.py`, `Platform.NUMBER`, `Platform.SELECT`; aggiunta pulizia centralizzata in `__init__.py` (`_async_cleanup_legacy_entities`) per rimuovere dall'`EntityRegistry` eventuali entità legacy `number`, `select`, `time` e `switch` obsoleti.
- Estratto `flow_helpers.py` da `config_flow.py` eliminando duplicazioni e aggiornato `apply_options_in_place()`, `ZoneRuntimeState.update_from_config()` e isolamento `use_power_sensor` in `coordinator.py`.

### 7. Ripetizione Notifiche Error / Warning (`notify_repeat_enabled`)
- Aggiunte nella Sezione 6 (`Notifiche e Livello Avvisi`) e Step 4 Wizard le opzioni `notify_repeat_enabled` (default `True`), `notify_error_repeat_minutes` (default `10 min`) e `notify_warning_repeat_minutes` (default `30 min`).
- Implementato in `notifier.py`, `coordinator.py`, `generator_lifecycle.py` e `climate.py` il timer/tracciamento per ripetere gli avvisi `ERROR` (`Problema Sensori`) e `WARNING` (accensione manuale, fallback cooldown, finestre aperte in attesa/pausa) finché la condizione non rientra.
