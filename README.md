# <img src="custom_components/smart_zone_heating/brand/icon.png" width="48" height="48" align="absmiddle" alt="Smart Zone Heating Icon" /> Smart Zone Heating for Home Assistant

[![HACS Validation](https://img.shields.io/github/actions/workflow/status/pasmimmo/ha-smart-zone-heating/validate.yml?label=HACS%20%26%20Hassfest)](https://github.com/pasmimmo/ha-smart-zone-heating/actions)
[![Version](https://img.shields.io/badge/version-2.0.0-brightgreen.svg)](https://github.com/pasmimmo/ha-smart-zone-heating/releases)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.12.2%2B-41BDF5.svg)](https://www.home-assistant.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

📖 **Documentazione Completa / Full Documentation:**
* 🇮🇹 **[Manuale Completo in Italiano (`docs/IT.md`)](docs/IT.md)**
* 🇬🇧 **[Complete English Documentation (`docs/EN.md`)](docs/EN.md)**

---

## 🇮🇹 Panoramica (Italiano)

**Smart Zone Heating** è un'integrazione custom per **Home Assistant** progettata per orchestrare impianti di riscaldamento multi-zona ($1 \dots 10$ zone o piani indipendenti) pilotando le relative **elettrovalvole di zona** e un **Generatore di Calore comune** comandato da relè / contatto pulito (stufe a pellet idro, termocamini, caldaie a biomassa o tradizionali, pompe di calore).

```mermaid
flowchart LR
    subgraph IN["1. Ingressi e Sensori"]
        T["Sensori Temp Zone 1..N"]
        W["Gruppi Finestre per Piano"]
        P["Sensore Potenza Generatore (W)"]
        S["Programmazione Settimanale 7x48 / Target"]
    end

    subgraph CORE["2. Coordinator Smart Zone Heating"]
        TH["Tolleranza Freddo / Caldo"]
        WIN["Inibizione o Timer Finestra (30 min)"]
        FS["Fail-Safe & HA Repairs (5s)"]
        LC["Ciclo Vita Generatore & Priorita Idraulica"]
    end

    subgraph OUT["3. Attuatori, Controlli e Avvisi"]
        VZ["Valvole di Zona 1..N"]
        HG["Generatore Comune"]
        UI["Panel/Card Settimanale, Termostati & Diagnostica"]
        LOG["Logbook SZH & Notifiche (Error/Warn/Info/Debug)"]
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

### ✨ Funzionalità Principali
* **Termostati Multi-Zona Nativi (`climate`):** crea automaticamente un termostato `[SZH] Termostato <Zona>` per ciascuna zona con modalità `Heat`/`Off`, 4 fasce orarie con **nome personalizzato** (`Fascia 1..4`) + **Fuori Casa** (preset fissi) e override temporaneo (**Nessuno** / `none`) che non altera i preset salvati.
* **Priorità Idraulica Garantita:** apre le valvole richieste *prima* di accendere il generatore (bloccando l'accensione se tutte le valvole richieste sono indisponibili) e spegne il generatore *prima* di chiudere le valvole.
* **Controlli Essenziali sul Dispositivo & Menu Ingranaggio Unificato:** la pagina Dispositivo mostra solo i **`Controlli`** quotidiani (termostati, `Attiva Termostati`, `Fuori Casa`, `Programmazione Oraria`) e la **`Diagnostica`** live. Tutti i parametri sono riorganizzati per tema in **5 sezioni dirette sotto l'ingranaggio `Configura`**: 1. *Impianto, Tolleranze e Fasce*; 2. *Zone / Piani, Preset e Finestre*; 3. *Generatore di Calore e Sensore Watt*; 4. *Sicurezza Idraulica e Protezione Switch*; 5. *Notifiche e Promemoria*.
* **Pannello Laterale Dual-Tab (`Panoramica` + `Programmazione`) & Lovelace Card:** pannello laterale dedicato **Smart Zone Heating** con tab iniziale **Panoramica** (stato generatore/Watt, toggle rapidi, card live per ogni piano con controllo target/preset/valvole/finestre) e tab **Programmazione Settimanale (`Ore × Giorni`, 30 min)** con click/drag, scorciatoie Feriali/Weekend, copia tra piani e Lovelace Card custom auto-registrata (`custom:szh-schedule-card`), salvando live via WebSocket senza ricaricamento.
* **Programmazione Predefinita a 4 Fasce & Fuori Casa Globale:** parte subito con una programmazione standard (`07:00`, `13:00`, `18:00`, `22:00`, personalizzabile dalla griglia settimanale), switch **`[SZH] Programmazione Oraria`** nei Controlli e soli **nomi opzionali** (`Fascia 1..4`) regolabili in Sezione 1.
* **Aggiunta e Rimozione Dinamica Zone/Piani (`Sezione 2`), Migrazione Automatica `v1.x -> v2.0`, Diagnostica Nativa & Repairs:** aggiungi o rimuovi piani direttamente dal menu Ingranaggio senza ricreare l'integrazione, aggiorna da v1.x senza perdere configurazioni (migrazione automatica `VERSION = 2`), scarica il report JSON da *Diagnostica* e ricevi issue automatiche in *Riparazioni* se hardware critico resta indisponibile.
* **Localizzazione Completa IT / EN (`translation_key`):** nomi entità, stati ENUM di generatore/valvole, card/pannello settimanale e menu di configurazione adattati automaticamente alla lingua di Home Assistant (`>= 2026.12.2`).
* **Gruppi Sensori Finestre per Piano (`[SZH] Finestre <Zona>`):** associa più sensori finestra per piano; a riscaldamento spento inibisce subito il termostato (`OFF`) fino alla chiusura, mentre a riscaldamento acceso invia notifica `Warning` e spegne dopo il ritardo impostabile (default `30 min`).
* **Tolleranze Indipendenti Caldo / Freddo (`0.0`–`2.0 °C`):** soglie separate `Tolleranza Freddo` e `Tolleranza Caldo` gestibili dal menu ingranaggio (stile `GenericThermostat` di Home Assistant).
* **Gestione Anticipata (Prossima Ora — Sezione 1 del Menu Ingranaggio):** attivabile con un toggle in Sezione 1 (`lookahead_enabled`, default attivo): prima di avviare da freddo una zona spenta controlla le **prossime 2 caselle (`<= 60 minuti`)** e salta l'accensione (con 1 notifica `Info`) se entra `Spento` oppure se `temp_attuale > (target_futuro - tolleranza_freddo)`. **Non viene applicata se la stufa è già accesa per un altro piano**, rispetta gli override manuali e lascia invariate le regole finestre.
* **Stima Ciclo Vita Generatore e Smaltimento Calore (Watt + Timer Fallback):** stima la fase operativa del generatore (`Spento`, `In avvio`, `In funzione`, `Smaltimento calore`, `Acceso manualmente`), mantenendo aperta la valvola di smaltimento finché l'assorbimento elettrico non scende sotto la soglia in Watt (es. `< 10 W`) con timer in minuti come paracadute automatico.
* **Rilevamento Accensione Manuale:** se il consumo in Watt supera la soglia a termostati spenti, apre automaticamente la valvola di sicurezza per far circolare l'acqua.
* **Controllo Esclusivo degli Switch:** se attivo, nasconde gli switch fisici dalla dashboard di Home Assistant e annulla istantaneamente qualsiasi modifica manuale non conforme.
* **Nomi Entità Standardizzati (`[SZH] <Nome>`) e Diagnostica Live:** tutte le entità create dall'integrazione hanno il prefisso `[SZH]` (`[SZH] Generatore`, `[SZH] Consumo Generatore`, `[SZH] Temperatura <Zona>`, `[SZH] Valvola <Zona>`, `[SZH] Finestre <Zona>`, `[SZH] Stato Sistema`) per trovarle subito in Home Assistant.
* **Tracciamento Nativo nel Registro Attività (`SZH`) e Notifiche Strutturate (`Error` / `Warning` / `Info` / `Debug`) con Friendly Name:** con ripetizione configurabile di **Error** (default `10 min`) e **Warning** (default `30 min`) finché non risolti.

### 🛠️ Installazione Rapida (HACS)
1. Apri **HACS** $\rightarrow$ menu in alto a destra $\rightarrow$ **Repository personalizzati**.
2. Aggiungi `https://github.com/pasmimmo/ha-smart-zone-heating` con categoria **Integrazione**.
3. Scarica **Smart Zone Heating**, riavvia Home Assistant e aggiungila da **Impostazioni $\rightarrow$ Dispositivi e servizi $\rightarrow$ Aggiungi integrazione**.

👉 **[Leggi il Manuale Completo in Italiano (`docs/IT.md`)](docs/IT.md)** per la spiegazione dettagliata di tutte le schermate, del Device pulito e del menu ingranaggio **Configura**.

---

## 🇬🇧 Overview (English)

**Smart Zone Heating** is a custom integration for **Home Assistant** designed to orchestrate multi-zone heating systems ($1 \dots 10$ independent zones or floors) by controlling **motorized zone valves** and a common **Heat Generator** via a dry-contact / relay switch (pellet hydro-stoves, wood thermo-stoves, boilers, heat pumps).

```mermaid
flowchart LR
    subgraph IN["1. Inputs & Sensors"]
        T["Zone Temp Sensors 1..N"]
        W["Per-Floor Window Groups"]
        P["Generator Power Sensor (W)"]
        S["Weekly 7x48 Schedule / Card Target"]
    end

    subgraph CORE["2. Smart Zone Heating Coordinator"]
        TH["Cold / Hot Tolerance Control"]
        WIN["Immediate Inhibition or Window Timer (30 min)"]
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

### ✨ Key Features
* **Native Multi-Zone Thermostats (`climate`):** creates a `[SZH] Termostato <Zone>` entity per zone with `Heat`/`Off` modes, 4 customizable named schedule presets (**Slot 1..4**) + **Away** (fixed presets), and temporary manual override (**None** / `none`) without overwriting preset temperatures.
* **Hydraulically Safe Actuation Ordering:** opens required zone valves *before* turning on the heat generator and turns off the heat generator *before* closing zone valves.
* **Clean Device Page & Unified Gear Menu:** the Device page keeps only daily **`Controls`** (thermostats, `Attiva Termostati`, `Fuori Casa`, `Programmazione Oraria`) and live **`Diagnostics`**. All configuration options are organized by theme into **5 direct sections inside the `Configure` gear menu**: 1. *System, Tolerances & Schedule Slots*; 2. *Zones / Floors, Presets & Windows*; 3. *Heat Generator & Watt Sensor*; 4. *Plant Safety & Switch Protection*; 5. *Notifications & Reminders*.
* **Dual-Tab Sidebar Panel (`Overview` + `Schedule`) & Lovelace Card:** dedicated **Smart Zone Heating** sidebar panel opening on a live **Overview** tab (generator phase/Watt telemetry, quick switches, per-floor cards with target/preset/valve/window controls) plus the **Weekly Schedule (`Hours × Days`, 30-min)** editor with click/drag painting, Weekday/Weekend fill helpers, cross-floor copying, and auto-registered Lovelace card (`custom:szh-schedule-card`), persisting live via WebSocket without entry reload.
* **Default 4-Slot Schedule & Global Away Mode:** ships with a ready-to-use default schedule (`07:00`, `13:00`, `18:00`, `22:00`, customizable visually in the weekly timetable), **`[SZH] Weekly Schedule`** control switch, and optional custom preset labels (`Fascia 1..4`) in Section 1.
* **Dynamic Add / Remove Floors (`Section 2`), Seamless `v1.x -> v2.0` Migration, Native HA Diagnostics & Repairs:** add or remove floors directly from the Gear Menu with automatic Entity Registry cleanup, upgrade seamlessly from `v1.x` via native `VERSION = 2` migration, export redacted JSON snapshots from Home Assistant Diagnostics, and track unavailable hardware via HA Repairs issues.
* **Full EN / IT Entity & UI Localization (`translation_key`):** native English `strings.json` + Italian/English translations across all entity names, generator/valve `ENUM` states, visual scheduler UI, and config/options flows (**requires Home Assistant `>= 2026.12.2`**).
* **Per-Floor Window Sensor Groups (`[SZH] Finestre <Zone>`):** group window sensors per floor; inhibits/turns `OFF` idle thermostats immediately until windows close, or sends a `Warning` notification and shuts off after a configurable delay (default `30 min`) when heating is active.
* **Separate Cold & Hot Tolerances (`0.0`–`2.0 °C`):** independent `Cold tolerance` and `Hot tolerance` thresholds configured via the Gear Menu.
* **Lookahead Management (Next Hour — Gear Menu Section 1):** toggled directly inside Gear Menu Section 1 (`lookahead_enabled`, default `True`): before cold-starting an idle zone, checks the **next 2 weekly cells (`<= 60 min`)** and skips ignition (logging 1 `Info` alert) if `Off` arrives or `current_temp > (future_target - cold_tolerance)`. **Ignored when the generator is already ON for another floor**, honors manual overrides, and preserves window rules unchanged.
* **Generator Lifecycle Estimation & Smart Heat Dissipation (Watt + Timer Fallback):** tracks generator phases (`OFF`, `STARTING`, `RUNNING`, `STOPPING_COOLDOWN`, `MANUAL_OVERRIDE`) and keeps a designated cooldown zone valve open after shutdown until power draw drops below the Watt threshold, with a configurable fallback timer.
* **Manual Ignition Safety:** if generator power exceeds the threshold while thermostats are off, automatically opens a safety zone valve.
* **Exclusive Switch Control:** hides physical switches from Home Assistant dashboards and immediately reverts manual changes that conflict with the calculated state.
* **Standardized `[SZH]` Entity Naming & Live Diagnostics:** all integration entities use the `[SZH]` prefix (`[SZH] Generatore`, `[SZH] Consumo Generatore`, `[SZH] Temperatura <Zone>`, `[SZH] Valvola <Zone>`, `[SZH] Finestre <Zone>`) in the *Diagnostics* panel.
* **Unified Activity Logbook Attribution (`SZH`) & Structured Notifications (`Error` / `Warning` / `Info` / `Debug`):** with configurable repeat reminders for unresolved **Errors** (default `10 min`) and active **Warnings** (default `30 min`).

👉 **[Read the Complete English Documentation (`docs/EN.md`)](docs/EN.md)** for a step-by-step guide to the setup wizard, clean Device page, and 5-section **Configure** gear menu.

---

## 💻 Sviluppo, Modifica e Test in Locale (Local Development)

Nella cartella isolata [`.dev-tools/`](.dev-tools/README.md) *(ignorata da HACS durante l'installazione utente, che scarica solo `custom_components/smart_zone_heating`)* è presente l'ambiente completo per sviluppare, modificare e testare l'integrazione su **Home Assistant 2026.12.2** (Python 3.14) tramite Docker, senza installare dipendenze sulla macchina host.

### 1. Eseguire i test automatici e il linter (`pytest` + `ruff`)
```powershell
docker compose -f .dev-tools/docker-compose.test.yml run --rm test-runner
```
Questo comando compila tutti i moduli Python, esegue il linter **Ruff** e lancia gli scenari di test end-to-end (inclusi griglia settimanale 7×48 e WebSocket API, Gestione Anticipata 1h, diagnostica/Repairs, aggiunta/rimozione dinamica zone, tolleranze caldo/freddo, preset fissi/`none`, notifiche `[SZH]` `Info`/ripetute, gruppi finestre per piano, ciclo vita generatore, accensione manuale e reload senza errori listener).

### 2. Avviare Home Assistant Live da Browser (`http://localhost:8123`)
Per testare manualmente l'integrazione da Chrome con dispositivi simulati già configurati (3 switch relè, 2 slider temperatura, 1 slider potenza Watt e 3 sensori finestra definiti in `.dev-tools/sandbox/config/configuration.yaml`):
```powershell
docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox up -d ha-sandbox
```
* Apri **`http://localhost:8123`** nel browser.
* La cartella `custom_components/smart_zone_heating` è montata in live-reload: dopo aver modificato il codice Python ti basta eseguire:
  ```powershell
  docker restart ha-smart-zone-test
  ```
* Per fermare il container live al termine delle prove:
  ```powershell
  docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox down
  ```

---

## 🤝 Crediti / Credits

* **Ideazione, architettura impianto e casi d'uso reali:** [@pasmimmo](https://github.com/pasmimmo)
* **Sviluppo in Pair Programming, codice e documentazione:** **Antigravity** *(Google DeepMind)*

## 📄 License

Distributed under the **MIT License**. See [LICENSE](LICENSE) for more information.
