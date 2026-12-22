# <img src="custom_components/smart_zone_heating/brand/icon.png" width="48" height="48" align="absmiddle" alt="Smart Zone Heating Icon" /> Smart Zone Heating for Home Assistant

[![Validate (HACS, Hassfest & Ruff)](https://github.com/pasmimmo/ha-smart-zone-heating/actions/workflows/validate.yml/badge.svg)](https://github.com/pasmimmo/ha-smart-zone-heating/actions/workflows/validate.yml)
[![Pytest & SonarCloud](https://github.com/pasmimmo/ha-smart-zone-heating/actions/workflows/sonar.yml/badge.svg)](https://github.com/pasmimmo/ha-smart-zone-heating/actions/workflows/sonar.yml)
[![Super-Linter](https://github.com/pasmimmo/ha-smart-zone-heating/actions/workflows/super-linter.yml/badge.svg)](https://github.com/pasmimmo/ha-smart-zone-heating/actions/workflows/super-linter.yml)
[![Quality Gate Status](https://sonarcloud.io/api/project_badges/measure?project=pasmimmo_ha-smart-zone-heating&metric=alert_status)](https://sonarcloud.io/summary/new_code?id=pasmimmo_ha-smart-zone-heating)
[![Latest Release](https://img.shields.io/github/v/release/pasmimmo/ha-smart-zone-heating?color=brightgreen)](https://github.com/pasmimmo/ha-smart-zone-heating/releases)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.12.2%2B-41BDF5.svg)](https://www.home-assistant.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

📖 **Documentazione Completa / Full Documentation:**
* 🇮🇹 **[Manuale Completo in Italiano (`docs/IT.md`)](docs/IT.md)**
* 🇬🇧 **[Complete English Documentation (`docs/EN.md`)](docs/EN.md)**

---

## 🇮🇹 Panoramica (Italiano)

**Smart Zone Heating** (`smart_zone_heating`) orchestra impianti di riscaldamento multi-zona ($1 \dots 10$ piani o ambienti) dotati di **elettrovalvole di zona** e un **generatore di calore comune** (stufe a pellet idro, termocamini, caldaie a biomassa o tradizionali, pompe di calore) all'interno di un unico dispositivo Home Assistant prefissato **`[SZH]`**.

```mermaid
flowchart LR
    subgraph IN["1. Sensori & Programmazione"]
        T["Sensori Temperatura 1..N"]
        W["Gruppi Finestre per Piano"]
        P["Sensore Potenza Watt (W)"]
        S["Griglia Settimanale 7x48"]
    end

    subgraph CORE["2. Coordinator Smart Zone Heating"]
        TH["Tolleranze Freddo / Caldo"]
        GRD["Gestione Finestre & Anticipata 1h"]
        FS["Fail-Safe Sensori & Repairs"]
        LC["Ciclo Vita & Priorità Idraulica"]
    end

    subgraph OUT["3. Impianto & Interfaccia"]
        VZ["Valvole di Zona 1..N"]
        HG["Generatore Comune"]
        UI["Pannello Panoramica / Settimanale & Termostati"]
        LOG["Logbook SZH & Notifiche"]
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

### Funzionalità Principali *(approfondite nel [Manuale Italiano](docs/IT.md#3-funzionalità-del-sistema))*

| Funzionalità | Descrizione sintetica |
| :--- | :--- |
| **Priorità idraulica & Ciclo vita Watt** | Apre le valvole richieste *prima* del generatore; allo spegnimento ferma *prima* il generatore e mantiene aperta la valvola di sicurezza finché i consumi Watt scendono stabilmente sotto soglia per il timer impostato (`cooldown_minutes`, o subito allo spegnimento senza sensore Watt). |
| **[Gestione Finestre per Piano](docs/IT.md#31-gestione-finestre-per-piano)** | Inibisce subito il termostato (`OFF`) se aperto a riposo e ripristina `HEAT` alla chiusura; a riscaldamento attivo avvisa (`Warning`) e spegne solo dopo il ritardo impostato (`30 min` default). |
| **[Controllo Esclusivo degli Switch](docs/IT.md#32-controllo-esclusivo-degli-switch)** | Nasconde gli switch fisici gestiti e annulla automaticamente eventuali manomissioni manuali non conformi. |
| **[Tolleranze & Preset Globali](docs/IT.md#33-tolleranze-termiche-e-preset-fissi-vs-temporanei)** | Tolleranze caldo/freddo separate (`0.0`–`2.0 °C`), **`1..10` preset globali dinamici** (es. *Comfort*, *Eco*, *Notte*) + `Fuori Casa` e override temporaneo `Nessuno` con scadenza configurabile (`180 min` / 3 ore default) e contatore diagnostico. |
| **[Pannello Dual-Tab & Griglia 7×48](docs/IT.md#34-programmazione-settimanale-748-e-pannello-laterale)** | Pannello laterale dedicato (**Panoramica** + **Programmazione** per piano a blocchi da `30 min`) + card Lovelace `custom:szh-schedule-card`, salvataggio live via WebSocket. |
| **[Gestione Anticipata (1 Ora)](docs/IT.md#35-gestione-anticipata-orizzonte-1-ora)** | Evita avvii a freddo inutili se entro 1 ora arriva `Spento` o un target inferiore già coperto (`T > target_futuro - tolleranza_freddo`), ignorata se la stufa è già accesa per un altro piano. |
| **Sicurezza manuale & Fail-Safe** | Apre una valvola di sfogo in caso di accensione manuale (via Watt), blocca il generatore su valvole indisponibili e crea segnalazioni in *Home Assistant Repairs*. |
| **Dispositivo pulito & Menu Ingranaggio** | Solo controlli quotidiani e diagnostica sul Dispositivo; configurazione ordinata in 5 sezioni tematiche, aggiunta/rimozione dinamica di preset e zone e migrazione automatica da `v1.x`/`v2.0`. |
| **Notifiche Mobile App & Logbook** | Registro attività causale (`[SZH]`) e canali Companion App dedicati (`SZH Error` alta priorità sul 1° errore, promemoria e `Info`/`Warning` default, `Debug` silenzioso). |

### Installazione Rapida (HACS)
1. **HACS** → menu in alto a destra → **Repository personalizzati** → aggiungi `https://github.com/pasmimmo/ha-smart-zone-heating` (**Integrazione**).
2. Scarica **Smart Zone Heating** (richiede **Home Assistant `>= 2026.12.2`**), riavvia Home Assistant e aggiungi l'integrazione da **Impostazioni → Dispositivi e servizi**.

---

## 🇬🇧 Overview (English)

**Smart Zone Heating** (`smart_zone_heating`) orchestrates multi-zone heating systems ($1 \dots 10$ floors or zones) with **motorized zone valves** and a common **Heat Generator** (pellet hydro-stoves, wood thermo-stoves, biomass or standard boilers, heat pumps) inside one unified **`[SZH]`** Home Assistant Device.

```mermaid
flowchart LR
    subgraph IN["1. Sensors & Schedule"]
        T["Room Temp Sensors 1..N"]
        W["Per-Floor Window Groups"]
        P["Watt Power Sensor (W)"]
        S["Weekly 7x48 Grid"]
    end

    subgraph CORE["2. Smart Zone Heating Coordinator"]
        TH["Cold / Hot Tolerances"]
        GRD["Window Groups & 1h Lookahead"]
        FS["Sensor Fail-Safe & Repairs"]
        LC["Generator Lifecycle & Hydraulic Order"]
    end

    subgraph OUT["3. Plant & UI"]
        VZ["Zone Valves 1..N"]
        HG["Common Heat Generator"]
        UI["Overview / Schedule Panel & Thermostats"]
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

### Key Features *(detailed in the [English Manual](docs/EN.md#3-features-deep-dive))*

| Feature | Summary |
| :--- | :--- |
| **Hydraulic priority & Watt lifecycle** | Opens required zone valves *before* starting the generator; turns the generator off *before* closing valves and runs **heat dissipation** keeping the safety valve open until Watts stay below threshold for `cooldown_minutes` (or starting at shutdown without a Watt sensor). |
| **[Per-Floor Window Management](docs/EN.md#31-per-floor-window-management)** | Immediately inhibits (`OFF`) idle floors until closed and restores `HEAT`; when heating is active, warns and shuts down only after the configured delay (`30 min` default). |
| **[Exclusive Switch Control](docs/EN.md#32-exclusive-switch-control)** | Hides managed physical switches and immediately reverts unauthorized manual toggles. |
| **[Tolerances & Global Presets](docs/EN.md#33-coldhot-tolerances-and-fixed-vs-temporary-presets)** | Separate cold/hot tolerances (`0.0`–`2.0 °C`), **`1..10` dynamic global presets** (e.g. *Comfort*, *Eco*, *Night*) + `Away`, and temporary `None` overrides with configurable fixed expiry (`180 min` / 3 h default) and diagnostic counter. |
| **[Dual-Tab Panel & 7×48 Schedule](docs/EN.md#34-748-weekly-schedule--sidebar-panel)** | Dedicated **Smart Zone Heating** sidebar panel (**Overview** + per-floor `30-min` **Schedule** editor) and `custom:szh-schedule-card`, persisted live via WebSocket. |
| **[Lookahead Management (1h Horizon)](docs/EN.md#35-lookahead-management-1-hour-horizon)** | Defers pointless cold starts when `Off` or a colder target covered by current room temp arrives within 1 hour (`T > future_target - cold_tolerance`); bypassed if another floor keeps the stove ON. |
| **Manual ignition & Fail-Safe** | Opens a relief valve if the generator is lit manually (via Watt draw), blocks unsafe startups, and creates native *Home Assistant Repairs* issues & redacted Diagnostics. |
| **Clean Device Page & Gear Menu** | Keeps only daily Controls and Diagnostics on the Device page; organizes all configuration into 5 thematic Gear Menu sections with dynamic presets/zones management and automatic `v1.x`/`v2.0 -> v2.1` migration. |
| **Companion App Notification Channels** | Causal Logbook (`[SZH]`) and dedicated Android/iOS channels (`SZH Error` urgent on 1st error, `Info`/`Warning`/reminders at default delivery, `Debug` always silent). |

---

## 💻 Local Development & Testing (`.dev-tools/`)

See [`.dev-tools/README.md`](.dev-tools/README.md) *(excluded from HACS user installs)* to run automated `pytest` + Ruff checks and the live Home Assistant `2026.12.2` Docker sandbox at `http://localhost:8123`:

```powershell
docker compose -f .dev-tools/docker-compose.test.yml run --rm test-runner
docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox up -d ha-sandbox
```

## 🤝 Credits & License

* **Concept, plant architecture & real-world design:** [@pasmimmo](https://github.com/pasmimmo)
* **Development & documentation:** **Antigravity** *(Google DeepMind)*
* **License:** [MIT License](LICENSE)
