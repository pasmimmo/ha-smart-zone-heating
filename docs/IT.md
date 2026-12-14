# 🇮🇹 Smart Zone Heating — Manuale Completo (Italiano)

**[⬅️ Torna al README principale](../README.md)** | **[🇬🇧 Read in English](EN.md)**

---

## 📑 Indice

1. [Panoramica e Caso d'Uso Reale](#-1-panoramica-e-caso-duso-reale)
2. [Come Funziona la Logica Interna (Macchina a Stati e Ciclo Vita Generatore)](#-2-come-funziona-la-logica-interna-macchina-a-stati-e-ciclo-vita-generatore)
3. [Installazione (HACS e Manuale)](#-3-installazione-hacs-e-manuale)
4. [Wizard di Prima Configurazione](#-4-wizard-di-prima-configurazione)
5. [Guida alla Pagina Dispositivo (`Controlli` e `Diagnostica`)](#-5-guida-alla-pagina-dispositivo-controlli-e-diagnostica)
6. [Configurazione Impianto (Menu Ingranaggio `Configura` — 5 Sezioni)](#-6-configurazione-impianto-menu-ingranaggio-configura--5-sezioni)
7. [Controllo Esclusivo degli Switch](#-7-controllo-esclusivo-degli-switch)
8. [Registro Attività (Logbook) e Sistema di Notifiche](#-8-registro-attività-logbook-e-sistema-di-notifiche)
9. [Sviluppo, Modifica e Test in Locale](#-9-sviluppo-modifica-e-test-in-locale)

---

## 💡 1. Panoramica e Caso d'Uso Reale

**Smart Zone Heating** (`smart_zone_heating`) è un'integrazione custom per **Home Assistant** progettata per orchestrare impianti di riscaldamento multi-zona ($1 \dots 10$ zone o piani indipendenti) dotati di **elettrovalvole di zona** e di un **Generatore di Calore comune** comandato da relè / contatto pulito (stufe a pellet idro, termocamini, caldaie a biomassa o tradizionali, pompe di calore).

### Perché i normali termostati di Home Assistant non bastano?
Nei generatori con **inerzia termica** (come una stufa idro o una caldaia con ciclo di post-circolazione), quando tutte le stanze raggiungono la temperatura target e il contatto pulito spegne il generatore:
1. Il generatore non si arresta istantaneamente, ma impiega diversi minuti per spegnere la fiamma e raffreddare lo scambiatore.
2. Se tutte le valvole di zona si chiudessero subito al raggiungimento del target, la pompa di circolazione spingerebbe contro un circuito idraulico chiuso, mandando il generatore in **sovratemperatura / blocco di sicurezza**.
3. Allo stesso modo, se qualcuno accende il generatore **manualmente dal display fisico** mentre i termostati di Home Assistant sono spenti, serve un'automazione di sicurezza che se ne accorga (leggendo l'assorbimento in Watt) e apra immediatamente una valvola di sfogo.

**Smart Zone Heating** risolve nativamente tutto questo all'interno di **un unico Dispositivo di Home Assistant**, con priorità idraulica garantita e tutte le entità prefissate con **`[SZH]`** per essere subito individuabili.

---

## ⚙️ 2. Come Funziona la Logica Interna (Macchina a Stati e Ciclo Vita Generatore)

L'integrazione valuta continuamente in tempo reale lo stato delle zone, delle finestre e del generatore secondo le fasi visibili in **`[SZH] Stato Sistema`** e stima il ciclo vita del generatore in [`generator_lifecycle.py`](../custom_components/smart_zone_heating/generator_lifecycle.py) (`Spento`, `In avvio`, `In funzione`, `Smaltimento calore`, `Acceso manualmente`).

### Architettura del Sistema (Mermaid)

```mermaid
flowchart LR
    subgraph IN["1. Ingressi e Sensori"]
        T["Sensori Temperatura Zone 1..N"]
        W["Gruppi Sensori Finestre per Piano"]
        P["Sensore Potenza Generatore (W)"]
        S["Programmazione Settimanale 7x48 / Target Card"]
    end

    subgraph CORE["2. Smart Zone Heating Coordinator"]
        TH["Regolazione Tolleranza Freddo / Caldo"]
        WIN["Inibizione Immediata o Timer Finestra"]
        FS["Fail-Safe Sensori & HA Repairs (5s)"]
        LC["Ciclo Vita Generatore & Priorita Idraulica"]
    end

    subgraph OUT["3. Attuatori, UI e Notifiche"]
        VZ["Switch Valvole di Zona 1..N"]
        HG["Switch Generatore Comune"]
        UI["Pannello/Card Settimanale, Controlli & Diagnostica"]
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

### Gestione Anticipata (Prossima Ora — Prossime 2 Caselle)

Attivabile o disattivabile tramite interruttore dedicato in **Sezione 1 del Menu Ingranaggio (`Configura`)** (`Abilita Gestione Anticipata`, attivo di default), senza parametri aggiuntivi da calibrare: prima di avviare da freddo una zona spenta, controlla l'orizzonte della **prossima ora (`<= 60 minuti` — le prossime 2 caselle da 30 min nel settimanale)** ed evita accensioni inutili se la stufa sta comunque per cambiare programma verso il basso o verso `Spento`:

1. **Quando scatta (solo prima di avviare da freddo una zona spenta, non in override manuale `Nessuno`):**
   * Se entro la prossima ora la programmazione passa a **`Spento (Off)`**, salta l'accensione.
   * Se entro la prossima ora il target scende (es. da `17.0 °C` a `16.0 °C`), confronta la temperatura attuale rispetto alla soglia del target futuro (`target_futuro − tolleranza_freddo`): ad esempio con `temp_attuale = 16.4 °C`, `target_attuale = 17.0 °C`, `tolleranza_freddo = 0.5 °C` e `target_futuro = 16.0 °C`, poiché `16.4 > (16.0 − 0.5 = 15.5)`, l'accensione viene **skippata**. Se invece la stanza fosse scesa a `15.4 °C`, accenderebbe normalmente.
2. **Eccezione fondamentale — Stufa già accesa per un altro piano:** se almeno un altro piano sta già tenendo acceso il generatore in questo ciclo, la **Gestione Anticipata non viene usata** (non si tratta di un avvio a freddo del generatore), quindi la zona parte regolarmente.
3. **Notifica `INFO` anti-spam & invarianza finestre:** al momento dell'entrata in skip registra una sola voce `ℹ️ [INFO]` nel Logbook/notifiche (`"accensione skippata, gestione anticipata: prossima ora target 16.0 (temp attuale 16.4)"`); non interrompe cicli già avviati e lascia completamente invariate le regole sulle finestre aperte.

```mermaid
flowchart TD
    Start(["Zona spenta in HEAT (no finestra aperta)"]) --> Th{"T <= target_attuale - cold_tol?"}
    Th -- No --> Idle["Resta spenta"]
    Th -- Si --> Guard{"Gestione Anticipata ON e NO override manuale?"}
    Guard -- No --> Fire["Accendi normalmente"]
    Guard -- Si --> StoveOn{"Stufa già accesa per un altro piano?"}
    StoveOn -- Si --> Fire
    StoveOn -- No --> Next1h["Leggi prossime 2 caselle (<= 60 min)"]
    Next1h --> OffCheck{"Prossima ora passa a Spento (Off)?"}
    OffCheck -- Si --> Skip["Skip accensione + 1 notifica INFO"]
    OffCheck -- No --> ColderCheck{"Target futuro < attuale e T > target_futuro - cold_tol?"}
    ColderCheck -- Si --> Skip
    ColderCheck -- No --> Fire
```

| Scenario (`tolleranza freddo = 0.5 °C`) | Piano 1 | Piano 2 (stanza in esame) | Prossime 2 caselle Piano 2 (`1h`) | Esito Piano 2 |
| :--- | :--- | :--- | :--- | :--- |
| **Skip prima di calo leggero** | `21.0 °C` (OFF) | `16.4 °C` (Target `17.0 °C`) | `16.0 °C` | **Skip + Info** (`16.4 > 15.5 °C`) |
| **Stanza davvero fredda sotto futuro** | `21.0 °C` (OFF) | `15.4 °C` (Target `17.0 °C`) | `16.0 °C` | **Accende** (`15.4 <= 15.5 °C`) |
| **Stufa già accesa per un altro piano** | `19.0 °C` (**ON**) | `16.4 °C` (Target `17.0 °C`) | `16.0 °C` o `Spento` | **Accende** (stufa già accesa) |
| **Prossima ora Spento (`<= 60m`)** | `21.0 °C` (OFF) | `16.4 °C` (Target `17.0 °C`) | `Spento` (`Off`) | **Skip + Info** (`prossima ora Spento`) |
| **Override manuale (`Nessuno`)** | `21.0 °C` (OFF) | `16.4 °C` -> impostato `18.0 °C` | `16.0 °C` o `Spento` | **Accende** (manuale prioritario) |

### Macchina a Stati (Ciclo Vita & Finestre)

```mermaid
stateDiagram-v2
    [*] --> OFF

    state "OFF - Spento / Inattivo" as OFF
    state "WINDOW_PAUSE - Inibito da Finestra" as WINDOW_PAUSE
    state "STARTING - In avvio (attesa Watt)" as STARTING
    state "RUNNING - Riscaldamento in funzione" as RUNNING
    state "STOPPING_COOLDOWN - Smaltimento calore" as COOLDOWN
    state "MANUAL_OVERRIDE - Accensione manuale (Warning)" as MANUAL

    OFF --> STARTING: Richiesta calore (T <= Target - Tolleranza Freddo) e Watt < soglia
    OFF --> RUNNING: Richiesta calore senza sensore Watt o Watt >= soglia
    STARTING --> RUNNING: Consumo >= soglia Watt
    OFF --> MANUAL: Termostati inattivi e Watt >= soglia (apre valvola sicurezza)
    MANUAL --> RUNNING: Nuova richiesta calore da un termostato
    MANUAL --> OFF: Consumo < soglia Watt

    OFF --> WINDOW_PAUSE: Finestra aperta a riposo (HVAC -> OFF)
    WINDOW_PAUSE --> OFF: Tutte le finestre chiuse (ripristino HEAT)

    RUNNING --> COOLDOWN: Tutte le zone >= Target + Tolleranza Caldo (Generatore OFF prima delle valvole)
    STARTING --> COOLDOWN: Tutte le zone soddisfatte o spegnimento
    RUNNING --> OFF: Tutte le zone soddisfatte con smaltimento disabilitato

    COOLDOWN --> OFF: Watt < soglia dopo stabilizzazione o scadenza timer fallback
    COOLDOWN --> RUNNING: Nuova richiesta calore (riapre valvola e accende generatore)
```

### Sequenza Operativa (Priorità Idraulica, Finestre e Smaltimento)

```mermaid
sequenceDiagram
    autonumber
    participant Sensori as Sensori Temp & Finestre
    participant SZH as Coordinator SZH
    participant Valvole as Switch Valvole Zona
    participant Gen as Generatore & Sensore W
    participant Notif as Logbook & Notifiche

    Note over Sensori,Notif: 1. Avvio Riscaldamento (Priorita Idraulica)
    Sensori->>SZH: Temp <= Target - Tolleranza Freddo
    SZH->>Valvole: turn_on Valvola Zona (PRIMA del generatore)
    Valvole-->>SZH: Stato valvola ON e disponibile
    SZH->>Gen: turn_on Generatore Comune
    SZH->>Notif: Logbook SZH + notifica INFO
    Gen-->>SZH: Potenza >= Soglia Watt (fase RUNNING)

    Note over Sensori,Notif: 2. Finestra Aperta durante Riscaldamento
    Sensori->>SZH: binary_sensor Finestra -> ON
    SZH->>Notif: Avviso WARNING + avvio timer (default 30 min)
    alt Chiusura prima della scadenza
        Sensori->>SZH: Tutte le finestre -> OFF
        SZH->>Notif: Annulla timer spegnimento (INFO)
    else Timer scaduto con finestra ancora aperta
        SZH->>Notif: Termostato OFF + notifica WARNING
        SZH->>Gen: turn_off Generatore
        SZH->>Valvole: turn_off Valvola Zona
    end

    Note over Sensori,Notif: 3. Target Raggiunto & Smaltimento Calore
    Sensori->>SZH: Temp >= Target + Tolleranza Caldo
    SZH->>Gen: turn_off Generatore Comune (PRIMA delle valvole)
    SZH->>Valvole: Mantieni o apri Valvola Smaltimento
    SZH->>Notif: Avvio smaltimento calore (INFO)
    alt Consumo Watt < Soglia dopo stabilizzazione
        Gen-->>SZH: Potenza sotto soglia (ciclo terminato)
    else Sensore Watt assente o timer paracadute scaduto
        SZH->>SZH: Scadenza timer cooldown (fallback)
    end
    SZH->>Valvole: turn_off Valvola Smaltimento
    SZH->>Notif: Fine smaltimento calore (INFO)
```

### Fase A — Riscaldamento in corso (`Riscaldamento: <Zone>`)
* Ogni zona confronta la temperatura del proprio sensore con la temperatura target tramite le soglie **Tolleranza Freddo** e **Tolleranza Caldo**:
  * **Richiesta calore ON:** quando $T_{\text{attuale}} \le T_{\text{target}} - \text{Tolleranza Freddo}$ (oppure strettamente $< T_{\text{target}}$ se entrambe le tolleranze sono `0.0 °C`).
  * **Richiesta calore OFF:** quando $T_{\text{attuale}} \ge T_{\text{target}} + \text{Tolleranza Caldo}$.
* Se **almeno una zona** richiede calore:
  1. Vengono aperte **prima** le valvole delle sole zone in richiesta.
  2. Solo se almeno una valvola richiesta è regolarmente disponibile viene acceso lo switch del **Generatore di Calore comune**.

### Fase B — Smaltimento Calore Residuo (`Smaltimento: <Zona>`)
* Non appena **tutte le zone** sono arrivate in temperatura (passaggio da *almeno una zona attiva* a *nessuna zona attiva*):
  1. Lo switch del **Generatore di Calore** viene spento (`OFF`) **prima** di chiudere le valvole.
  2. Se lo **Smaltimento Calore** è abilitato, l'integrazione forza l'apertura della **Valvola di smaltimento calore** designata (es. *Piano 1*) per dissipare il calore residuo dell'acqua.
  3. **Come decide quando chiudere la valvola di smaltimento?**
     * **Con Stima Ciclo Vita via Watt attiva (Primario):** attende i secondi di stabilizzazione iniziale (`power_grace_seconds`, default `15 s`) e mantiene aperta la valvola finché l'assorbimento elettrico del generatore è $\ge$ **Soglia funzionamento in Watt** (es. `10 W`). Appena il consumo scende sotto la soglia ($< 10\text{ W}$), il generatore ha terminato il ciclo di arresto e la valvola viene chiusa subito.
     * **Timer di Chiusura / Fallback:** se il monitoraggio in Watt non è attivo — oppure se la presa smart in Watt diventa `unavailable` durante lo smaltimento — la valvola resta aperta per il tempo impostato in **Temporizzazione chiusura (minuti)** (default `60 min`, monitorabile dal sensore **`[SZH] Timer Smaltimento`**) e poi si chiude in sicurezza.

### Fase C — Sicurezza Accensione Manuale (`Accensione manuale: <Zona>`)
* Se i termostati non stanno chiedendo calore e l'impianto non è in fase di smaltimento, ma il sensore in Watt rileva un assorbimento $\ge$ **Soglia funzionamento in Watt** (es. qualcuno ha acceso la stufa a mano dal pannello fisico):
  * Il ciclo vita del generatore passa in `Acceso manualmente` (`MANUAL_OVERRIDE`), l'integrazione apre automaticamente la **Valvola di sicurezza accensione manuale** e invia una notifica di **Warning**.
  * Quando i Watt tornano sotto la soglia, la valvola viene richiusa.

### Fase D — Protezione Guasti / Fail-Safe (`Problema: <Entità>`)
* Se il sensore di temperatura o la valvola di una zona diventa `unavailable` o `unknown` per oltre 5 secondi (dopo il grace period di avvio), quella zona interrompe per sicurezza la richiesta di calore, si accende il sensore binario **`[SZH] Problema Sensori`** e viene inviata una notifica di **Error**.

---

## 🛠️ 3. Installazione (HACS e Manuale)

### Metodo 1: Tramite HACS (Consigliato)
1. Apri **HACS** in Home Assistant.
2. Clicca sui 3 puntini in alto a destra $\rightarrow$ **Repository personalizzati** (*Custom repositories*).
3. Inserisci `https://github.com/pasmimmo/ha-smart-zone-heating` e seleziona la categoria **Integrazione** (*Integration*).
4. Scarica **Smart Zone Heating** e **riavvia Home Assistant**.

### Metodo 2: Installazione Manuale
1. Copia la cartella `custom_components/smart_zone_heating` dentro `/config/custom_components/smart_zone_heating` della tua istanza Home Assistant.
2. **Riavvia Home Assistant**.

> 🔄 **Aggiornamento da `v1.0.x` / `v1.1.x` / `v1.2.x`:** al primo riavvio su `v2.0.0`, Home Assistant esegue automaticamente la migrazione nativa del ConfigEntry (`VERSION = 2`), convertendo `hysteresis`, fasce `Giorno`/`Notte`/`Mattina..Notte` e orari storici nello schema `slot_1..4` con **Gestione Anticipata** attiva e rimuovendo eventuali vecchie entità `number`/`select`/`time` obsolete senza perdere la configurazione.

---

## 🧙‍♂️ 4. Wizard di Prima Configurazione

Vai in **Impostazioni $\rightarrow$ Dispositivi e servizi $\rightarrow$ Aggiungi integrazione** e cerca **Smart Zone Heating**:

### Wizard Passo 1: Configurazione Termostati e Zone
* **Nome dell'impianto** (es. *Riscaldamento Casa*).
* **Numero di zone termiche** ($1 \dots 10$).
* **Tolleranza al freddo (°C)** e **Tolleranza al caldo (°C)** (`0.0 °C`–`2.0 °C`, passo `0.1 °C`, default `0.3 °C`).
* **Abilita programmazione oraria automatica** (parte con i valori predefiniti `07:00`, `13:00`, `18:00`, `22:00` personalizzabili in seguito dal pannello laterale **Smart Zone Heating**).

### Wizard Passo 2: Termostato e Finestre di Zona
Ripetuto per ogni zona ($1 \dots N$):
* **Nome della zona** (es. *Piano 1*, *Piano 2*, *Zona Giorno*).
* **Switch valvola di zona** (`switch.*` che comanda l'elettrovalvola).
* **Sensore di temperatura** (`sensor.*` o `input_number.*` che legge la temperatura della stanza).
* **Temperature fisse predefinite (°C)** per **Fascia 1..4** e **Fuori Casa**.
* **Gruppo sensori finestre del piano** (`binary_sensor` multipli opzionali) e **Ritardo spegnimento finestra aperta** (default `30 min`).

### Wizard Passo 3: Generatore, Smaltimento e Ciclo Vita
* Configura lo switch del generatore comune, l'eventuale controllo esclusivo sugli switch, la valvola e il timer di smaltimento, l'eventuale sensore in Watt e il rilevamento accensione manuale.

### Wizard Passo 4: Notifiche Opzionali
* Scegli opzionalmente un servizio `notify.*` e il livello minimo degli avvisi (puoi anche confermare subito lasciando *Off* e configurarlo in seguito dall'ingranaggio).

---

## 📱 5. Guida alla Pagina Dispositivo (`Controlli` e `Diagnostica`)

Aprendo **Impostazioni $\rightarrow$ Dispositivi e servizi $\rightarrow$ Smart Zone Heating**, la pagina del dispositivo è volutamente essenziale: tutte le entità hanno il prefisso **`[SZH]`** e sono divise nei soli riquadri **Controlli** (uso quotidiano) e **Diagnostica** (sola lettura), mentre **tutte le impostazioni di configurazione sono raccolte nel menu ingranaggio `Configura`**.

### 🎛️ Riquadro `Controlli` (Uso Quotidiano)
1. **`[SZH] Termostato <Zona>` (`climate`)** *(prime voci in alto)*
   * Termostato nativo di Home Assistant per ciascuna zona (`Heat` / `Off`, 4 fasce con nomi personalizzati + **Fuori Casa** come preset fissi, oltre a **Nessuno** / `none` per regolazioni temporanee della temperatura fino al successivo cambio fascia).
2. **`[SZH] Attiva Termostati` (`switch`)**
   * Interruttore generale sincronizzato bidirezionalmente con i termostati di zona.
3. **`[SZH] Fuori Casa` (`switch`)**
   * Attiva con un solo clic il profilo **Fuori Casa** su tutte le zone; spegnendolo riporta tutte le zone alla fascia oraria corrente.
4. **`[SZH] Programmazione Oraria` (`switch`)**
   * Abilita o disabilita il cambio automatico di temperatura. Per gestire visivamente la settimana e controllare l'intero impianto a colpo d'occhio, apri il pannello laterale **Smart Zone Heating** organizzato in 2 tab:
     * **Tab `Panoramica` (Overview):** mostra lo stato live del generatore e i Watt, gli interruttori rapidi (*Abilita Termostati*, *Fuori Casa*, *Programmazione Oraria*), eventuali avvisi sensori e una card interattiva per ciascun piano (`+/- 0.5°C`, preset rapidi, `HEAT/OFF`, stato valvola e finestre).
     * **Tab `Programmazione` (Weekly Schedule):** matrice visiva `Ore × Giorni` (blocchi da `30 min` per piano) con pennello `Fascia 1..4`, `Fuori Casa` o `Spento`, oppure inseribile in dashboard tramite la card **`custom:szh-schedule-card`** auto-registrata *(supporta anche `view: overview`)*.

---

### 🩺 Riquadro `Diagnostica` (Stato a Colpo d'Occhio)

| Entità | Tipo | Cosa mostra a colpo d'occhio |
| :--- | :--- | :--- |
| **`[SZH] Stato Sistema`** | `sensor` | Fase corrente con le zone attive (*Inattivo*, *Riscaldamento: Piano 1*, *Smaltimento: Piano 1 (85W)*, *Accensione manuale: Piano 1 (120W)*, *Problema: ...*). |
| **`[SZH] Problema Sensori`** | `binary_sensor` | `OK` se tutti i dispositivi rispondono; `Problema` se uno switch o sensore diventa `unavailable` (elencato negli attributi). |
| **`[SZH] Timer Smaltimento`** | `sensor` | Minuti residui del timer di smaltimento calore *(visibile quando lo smaltimento calore è attivo)*. |
| **`[SZH] Generatore`** | `sensor` | Stato live dello switch del generatore (`SensorDeviceClass.ENUM` localizzato EN/IT: `Off`/`Spento`, `Starting`/`In avvio`, `Running`/`In funzione`, `Dissipating Heat`/`Smaltimento calore`, `Manual Override`/`Acceso manualmente`, `ON`, `Unavailable`/`Indisponibile`). |
| **`[SZH] Consumo Generatore`** | `sensor` | Potenza live in **`W`** letta dal sensore di consumo selezionato *(visibile quando il monitoraggio in Watt è attivo)*. |
| **`[SZH] Temperatura <Zona>`** | `sensor` | Temperatura live in **`°C`** letta dal sensore associato a ciascuna zona. |
| **`[SZH] Valvola <Zona>`** | `sensor` | Stato live dello switch valvola (`SensorDeviceClass.ENUM` localizzato EN/IT: **`ON`** / **`OFF`** / **`Indisponibile`**) + eventuale motivo di apertura forzata negli attributi. |
| **`[SZH] Finestre <Zona>`** | `binary_sensor` | Stato aggregato del gruppo finestre del piano (`Aperta`/`Chiusa`, visibile quando associati sensori finestra) + timer residuo e stato inibizione. |

> 💡 **Diagnostica avanzata e Repairs:** dalla pagina Dispositivo puoi scaricare in qualsiasi momento lo snapshot JSON completo (*Scarica diagnostica*), mentre eventuali entità critiche non disponibili oltre i 5s generano automaticamente una segnalazione in **Impostazioni → Sistema → Riparazioni** che sparisce al ripristino.

---

## ⚙️ 6. Configurazione Impianto (Menu Ingranaggio `Configura` — 5 Sezioni)

Cliccando sull'icona dell'**ingranaggio (`Configura`)** nella pagina del dispositivo si apre un menu diretto a **5 sezioni tematiche** (accesso in un clic senza percorsi a cascata):

### 1. Impianto, Tolleranze e Fasce
* **Nome dell'impianto** (`system_name`): rinomina dispositivo e titolo dell'integrazione in Home Assistant.
* **Tolleranza freddo (°C)** (`cold_tolerance`, `0.0`–`2.0 °C`, passo `0.1`, default `0.3 °C`): scarto sotto il target prima di avviare la richiesta di calore.
* **Tolleranza caldo (°C)** (`hot_tolerance`, `0.0`–`2.0 °C`, passo `0.1`, default `0.3 °C`): scarto sopra il target oltre il quale fermare la richiesta di calore.
* **Abilita Gestione Anticipata (prossima ora)** (`lookahead_enabled`, default attivo): prima di accendere da freddo una zona spenta, legge le **prossime 2 caselle (`<= 60 minuti`)** e salta l'accensione (con 1 notifica `Info`) se passa a `Spento` o se `temp_attuale > (target_futuro - tolleranza_freddo)`. **Non viene applicata se la stufa/generatore è già accesa per un altro piano**, non interrompe cicli già avviati e non modifica le regole sulle finestre aperte.
* **Nome Fascia 1..4 (opzionale)** (`slot_1_name`..`slot_4_name`): etichette opzionali mostrate sui termostati e nella griglia settimanale (lasciando vuoto ripristina il default `Fascia 1..4`).

### 2. Zone, Piani, Preset e Finestre
Seleziona la zona/piano da modificare oppure scegli **`➕ Aggiungi nuovo piano / zona`** / **`🗑️ Rimuovi un piano / zona`** (con pulizia automatica delle entità e riallineamento delle valvole di smaltimento/sicurezza):
* **Hardware zona:** **Nome del piano/zona**, **Switch valvola di zona** e **Sensore di temperatura ambiente** (con filtro automatico che esclude i sensori diagnostici di SZH).
* **Programmazione & Preset Fissi:** abilitazione programmazione sul piano e temperature fisse di ciascuna fascia (`Fascia 1..4` + `Fuori Casa`, condivise con i preset del termostato e con il pannello settimanale **Smart Zone Heating**).
* **Gruppo Finestre:** abilitazione controllo finestre, selezione multipla dei `binary_sensor` finestra/porta e **ritardo spegnimento a riscaldamento acceso** (default `30 min`).

### 3. Generatore di Calore e Sensore Watt
* **Generatore di calore comune** (`heater_entity`): seleziona lo switch (contatto pulito / relè) che comanda il generatore di calore.
* **Abilita monitoraggio generatore via Watt** (`use_power_sensor`): attiva/disattiva la stima del ciclo vita (`Spento`, `In avvio`, `In funzione`, `Smaltimento calore`, `Acceso manualmente`).
* **Sensore potenza generatore (Watt)** (`power_sensor`): presa smart / sensore elettrico in Watt associato al generatore (obbligatorio se il monitoraggio via Watt è attivo).
* **Soglia funzionamento in Watt** (`power_threshold_watt`, default `10 W`): soglia sopra la quale il generatore è considerato attivo.
* **Attesa stabilizzazione lettura (secondi)** (`power_grace_seconds`, default `15 s`): attesa iniziale allo spegnimento prima di controllare i Watt.

### 4. Sicurezza Idraulica e Protezione Switch
* **Gestisci smaltimento calore residuo** (`cooldown_enabled`): se attivo, mantiene aperta la valvola selezionata dopo lo spegnimento del generatore.
* **Valvola di smaltimento calore** (`cooldown_zone_id`): quale valvola di zona aprire durante lo smaltimento calore.
* **Timer chiusura / paracadute (minuti)** (`cooldown_minutes`, default `60 min`): durata massima apertura valvola (o paracadute di sicurezza quando è attivo il sensore Watt).
* **Attiva rilevamento accensione manuale** (`manual_safety_enabled`): apre automaticamente una valvola di sicurezza e invia un `Warning` se rileva consumo oltre soglia a termostati spenti (**richiede monitoraggio via Watt attivo in Sezione 3**).
* **Valvola di sicurezza accensione manuale** (`manual_safety_zone_id`): valvola da aprire in caso di accensione manuale (può coincidere o differire da quella di smaltimento).
* **Controllo esclusivo degli switch** (`exclusive_control`): se attivo, nasconde gli switch fisici gestiti e annulla istantaneamente eventuali modifiche manuali non conformi.

### 5. Notifiche e Promemoria
* **Servizio notifiche (`notify.*`)** (`notify_service`): seleziona il destinatario delle notifiche (es. app mobile o `notify.persistent_notification`) oppure `Off / None`.
* **Livello minimo notifiche** (`notify_level`): scegli tra **Disabilitate (`Off`)**, **Solo Errori (`Error`)**, **Warning + Errori**, **Info + Warning + Errori** (accensioni/spegnimenti/cambi fascia/ripristino finestre) e **Tutti gli eventi (`Debug`)**.
* **Ripeti notifiche finché non risolte** (`notify_repeat_enabled`, default attivo): abilita l'invio periodico di promemoria finché un evento critico resta aperto.
  * **Ripetizione Errori / Problemi (minuti)** (`notify_error_repeat_minutes`, default `10 min`, `0` = disattivata): ripete la notifica `🚨 [ERROR]` finché `[SZH] Problema Sensori` non rientra (`✅ [OK]`).
  * **Ripetizione Warning (minuti)** (`notify_warning_repeat_minutes`, default `30 min`, `0` = disattivata): ripete la notifica `⚠️ [WARN]` finché restano attivi accensione manuale, fallback smaltimento o finestra aperta in pausa/attesa.

---

## 🔒 7. Controllo Esclusivo degli Switch

* **Quando è ATTIVO (`ON`):**
  1. Gli switch fisici gestiti vengono **nascosti automaticamente** (`hidden_by: integration`) dalle dashboard automatiche di Home Assistant.
  2. Se uno switch fisico viene modificato manualmente in modo non conforme, l'integrazione **lo riporta istantaneamente allo stato calcolato**.
  3. Quando disinstalli l'integrazione o disattivi il Controllo Esclusivo, tutti gli switch fisici vengono **rilasciati e resi nuovamente visibili** automaticamente.
* **Quando è DISATTIVO (`OFF`):**
  1. Gli switch fisici restano visibili normalmente in Home Assistant e l'integrazione opera in modalità *edge-triggered*.

---

## 📜 8. Registro Attività (Logbook) e Sistema di Notifiche

Ogni evento usa il **Friendly Name** dell'entità (mai l'`entity_id` grezzo) sia nel **Registro Attività (`SZH`)** sia nelle **Notifiche**:

* **Nel Registro Attività (Logbook) dell'entità:**
  * `SZH: Valvola Zona Piano 1 -> on, Termostato Piano 1 (18.5<21.0)`
  * `SZH: Valvola Zona Piano 2 -> off, nessuna richiesta (21.5>=19.5)`
  * `SZH: Valvola Zona Piano 1 -> on, smaltimento calore (85W>=10W)`
  * `SZH: Stufa (Contatto Pulito) -> off, ripristino stato (controllo esclusivo)`
* **Nelle Notifiche (`Error` / `Warning` / `Info` / `Debug`):**
  Ogni notifica è strutturata su 3 righe chiare (`Status`, `Reason`, `Value`):
  ```text
  ℹ️[SZH] - nessuna richiesta
  [DEBUG] Status: Valvola Zona Piano 2 -> off,
  [DEBUG] Reason: nessuna richiesta
  [DEBUG] Value: 21.5>=19.5
  ```
  ```text
  ⚠️[SZH] - accensione manuale rilevata -> apertura sicurezza Piano 1
  [WARN] Status: Sensore Consumo Stufa (W) -> on,
  [WARN] Reason: accensione manuale rilevata -> apertura sicurezza Piano 1
  [WARN] Value: 120W >= 10W
  ```
  ```text
  🚨[SZH] - entità non disponibile
  [ERROR] Status: Sensore Temp Piano 1 -> unavailable,
  [ERROR] Reason: entità non disponibile
  ```

---

## 💻 9. Sviluppo, Modifica e Test in Locale

Nella cartella [`.dev-tools/`](../.dev-tools/README.md) del repository *(non installata da HACS sulle istanze degli utenti finali, poiché HACS scarica solo `custom_components/smart_zone_heating`)* è disponibile l'intero ambiente di test containerizzato su **Home Assistant 2026.12.2** (Python 3.14).

### A. Lanciare tutti i test automatici e il controllo codice (`pytest` + `ruff`)
```powershell
docker compose -f .dev-tools/docker-compose.test.yml run --rm test-runner
```

### B. Lanciare un'istanza Home Assistant Live da Browser (`http://localhost:8123`)
1. Avvia il container sandbox:
   ```powershell
   docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox up -d ha-sandbox
   ```
2. Apri Chrome su **`http://localhost:8123`**: troverai già pronti i 3 switch simulati (`Stufa (Contatto Pulito)`, `Valvola Zona Piano 1`, `Valvola Zona Piano 2`) e i 3 slider (`Sensore Temp Piano 1`, `Sensore Temp Piano 2`, `Sensore Consumo Stufa (W)`).
3. Modifica il codice in `custom_components/smart_zone_heating/` e applica le modifiche al volo con:
   ```powershell
   docker restart ha-smart-zone-test
   ```
4. Ferma l'istanza quando hai terminato:
   ```powershell
   docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox down
   ```
