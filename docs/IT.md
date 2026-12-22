# 🇮🇹 Smart Zone Heating — Manuale Completo (Italiano)

**[⬅️ Torna al README principale](../README.md)** | **[🇬🇧 Read in English](EN.md)**

---

## 📑 Indice

1. [Panoramica e Casi d'Uso](#1-panoramica-e-casi-duso)
2. [Come Funziona in Generale](#2-come-funziona-in-generale)
3. [Funzionalità del Sistema](#3-funzionalità-del-sistema)
   - [3.1 Gestione Finestre per Piano](#31-gestione-finestre-per-piano)
   - [3.2 Controllo Esclusivo degli Switch](#32-controllo-esclusivo-degli-switch)
   - [3.3 Tolleranze Termiche e Preset Fissi vs Temporanei](#33-tolleranze-termiche-e-preset-fissi-vs-temporanei)
   - [3.4 Programmazione Settimanale 7×48 e Pannello Laterale](#34-programmazione-settimanale-748-e-pannello-laterale)
   - [3.5 Gestione Anticipata (Orizzonte 1 Ora)](#35-gestione-anticipata-orizzonte-1-ora)
   - [3.6 Ciclo Vita Generatore, Smaltimento Calore e Accensione Manuale](#36-ciclo-vita-generatore-smaltimento-calore-e-accensione-manuale)
   - [3.7 Protezione Guasti, Fail-Safe e Home Assistant Repairs](#37-protezione-guasti-fail-safe-e-home-assistant-repairs)
   - [3.8 Registro Attività (SZH) e Sistema di Notifiche](#38-registro-attività-szh-e-sistema-di-notifiche)
4. [Installazione e Aggiornamento](#4-installazione-e-aggiornamento)
5. [Wizard di Prima Configurazione](#5-wizard-di-prima-configurazione)
6. [Pagina Dispositivo: Controlli e Diagnostica](#6-pagina-dispositivo-controlli-e-diagnostica)
7. [Configurazione Impianto (Menu Ingranaggio — 5 Sezioni)](#7-configurazione-impianto-menu-ingranaggio--5-sezioni)
8. [Sviluppo e Test in Locale](#8-sviluppo-e-test-in-locale)

---

## 1. Panoramica e Casi d'Uso

**Smart Zone Heating** (`smart_zone_heating`) è un'integrazione custom per **Home Assistant** progettata per orchestrare impianti di riscaldamento multi-zona ($1 \dots 10$ piani o ambienti indipendenti) dotati di **elettrovalvole di zona** e di un **generatore di calore comune** pilotato tramite relè o contatto pulito (stufe a pellet idro, termocamini, caldaie a biomassa o tradizionali, pompe di calore).

### Perché un termostato generico non basta
Negli impianti idronici con generatore unico e inerzia termica elevata, pilotare ogni stanza con termostati separati espone a tre criticità tipiche:

1. **Chiusura idraulica durante il raffreddamento:** quando le stanze arrivano in temperatura e il contatto pulito spegne il generatore, la fiamma e lo scambiatore restano caldi per diversi minuti. Chiudere immediatamente tutte le valvole blocca la circolazione dell'acqua, causando sovratemperature o blocchi di sicurezza.
2. **Sequenza di attuazione errata:** accendere il generatore prima che almeno una valvola sia aperta (o spegnerla prima del generatore) mette sotto sforzo la pompa di rilancio.
3. **Accensione manuale dal pannello fisico:** se qualcuno avvia la stufa direttamente dal display a bordo macchina mentre i termostati risultano spenti in Home Assistant, le valvole chiuse impediscono all'acqua calda di circolare.

**Smart Zone Heating** riunisce l'intero impianto in **un solo dispositivo Home Assistant**, coordinando valvole, generatore, orari, finestre e diagnostica in modo coerente sotto il prefisso **`[SZH]`**.

---

## 2. Come Funziona in Generale

Ad ogni variazione dei sensori (o al cambio orario di preset), il coordinator centrale valuta tutte le zone in tempo reale seguendo quattro passaggi logici:

1. **Raccolta dello stato attuale:** legge temperatura ambiente, stato dei gruppi finestra, preset attivo dal calendario settimanale (o eventuale modifica manuale sul termostato), modalità *Fuori Casa* e potenza istantanea del generatore (se presente il sensore in Watt).
2. **Calcolo della domanda termica:** ogni zona verifica se deve accendersi o spegnersi rispetto alle soglie configurate (**tolleranza freddo/caldo**), applicando le protezioni attive come **Gestione Finestre** e **Gestione Anticipata**.
3. **Attuazione con priorità idraulica:**
   - All'avvio apre **prima** le elettrovalvole delle zone richiedenti, verifica che almeno una valvola sia disponibile e poi accende il **generatore comune**.
   - Quando tutte le zone risultano soddisfatte spegne **prima** il **generatore comune**, quindi avvia l'eventuale fase di **smaltimento calore** mantenendo aperta la valvola designata.
   - Tutte le commutazioni fisiche possono essere protette dal **Controllo Esclusivo degli Switch**.
4. **Monitoraggio, sicurezza e notifiche:** controlla continuamente guasti di sensori/valvole (**Fail-Safe & Repairs**), eventuali accensioni manuali tramite sensore Watt e aggiorna il **Registro Attività (`SZH`)** e le notifiche configurate.

> 💡 Tutte le logiche specializzate citate sopra sono approfondite singolarmente nella successiva sezione **[3. Funzionalità del Sistema](#3-funzionalità-del-sistema)**.

### Architettura del Sistema

```mermaid
flowchart LR
    subgraph IN["1. Ingressi e Sensori"]
        T["Sensori Temperatura Zone 1..N"]
        W["Gruppi Finestre per Piano"]
        P["Sensore Potenza Generatore (W)"]
        S["Programmazione 7x48 & Override"]
    end

    subgraph CORE["2. Coordinator Smart Zone Heating"]
        TH["Domanda Termica (Tolleranze Freddo / Caldo)"]
        GRD["Filtri Operativi (Finestre & Gestione Anticipata)"]
        FS["Fail-Safe Sensori & HA Repairs"]
        LC["Ciclo Vita Generatore & Priorità Idraulica"]
    end

    subgraph OUT["3. Attuatori, Interfaccia e Avvisi"]
        VZ["Valvole di Zona 1..N"]
        HG["Generatore Comune"]
        UI["Pannello Panoramica/Settimanale, Termostati & Diagnostica"]
        LOG["Registro Attività SZH & Notifiche"]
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

### Ciclo di Vita e Stati Principali

```mermaid
stateDiagram-v2
    [*] --> OFF

    state "OFF - Impianto a riposo" as OFF
    state "STARTING - Richiesta inviata (attesa Watt)" as STARTING
    state "RUNNING - Riscaldamento attivo" as RUNNING
    state "STOPPING_COOLDOWN - Smaltimento calore" as COOLDOWN
    state "MANUAL_OVERRIDE - Accensione manuale (Warning)" as MANUAL

    OFF --> STARTING: Richiesta calore con sensore Watt configurato
    OFF --> RUNNING: Richiesta calore senza sensore Watt o Watt >= soglia
    STARTING --> RUNNING: Consumo >= soglia Watt
    OFF --> MANUAL: Termostati fermi ma Watt >= soglia (apre valvola sicurezza)
    MANUAL --> RUNNING: Un termostato richiede calore
    MANUAL --> OFF: Consumo < soglia Watt

    RUNNING --> COOLDOWN: Tutte le zone soddisfatte (Generatore OFF prima delle valvole)
    STARTING --> COOLDOWN: Richiesta annullata in avvio
    RUNNING --> OFF: Tutte le zone soddisfatte con smaltimento disattivo

    COOLDOWN --> OFF: "Consumi < soglia per intero timer (o scaduto timer senza sensore Watt)"
    COOLDOWN --> RUNNING: Nuova richiesta calore
```

### Sequenza Idraulica di Base

```mermaid
sequenceDiagram
    autonumber
    participant Sensori as Sensori Temp & Finestre
    participant SZH as Coordinator SZH
    participant Valvole as Valvole di Zona
    participant Gen as Generatore & Sensore W
    participant Notif as Logbook & Notifiche

    Note over Sensori,Notif: Avvio controllato (prima le valvole)
    Sensori->>SZH: T <= Target - Tolleranza Freddo
    SZH->>Valvole: turn_on Valvola Zona
    Valvole-->>SZH: Valvola disponibile e aperta
    SZH->>Gen: turn_on Generatore Comune
    SZH->>Notif: Logbook SZH + notifica INFO
    Gen-->>SZH: Potenza >= Soglia (RUNNING)

    Note over Sensori,Notif: Arresto e smaltimento calore (prima il generatore)
    Sensori->>SZH: Tutte le zone T >= Target + Tolleranza Caldo
    SZH->>Gen: turn_off Generatore Comune
    SZH->>Valvole: Mantieni / apri Valvola Smaltimento
    SZH->>Notif: Avvio smaltimento calore (INFO)
    alt Con sensore Watt configurato
        Gen-->>SZH: Attende consumo < Soglia (dopo attesa stabilizzazione)
        SZH->>SZH: Avvia countdown cooldown_minutes (azzera se risale >= Soglia)
    else Senza sensore Watt o sensore offline
        SZH->>SZH: Avvia subito countdown cooldown_minutes allo spegnimento
    end
    SZH->>Valvole: turn_off Valvola Smaltimento (allo scadere)
    SZH->>Notif: Fine smaltimento calore (INFO)
```

---

## 3. Funzionalità del Sistema

Questa sezione descrive nel dettaglio ogni funzionalità dell'integrazione e il suo comportamento pratico nell'impianto.

### 3.1 Gestione Finestre per Piano

* **A cosa serve:** impedisce di sprecare energia quando una o più finestre di un piano vengono aperte, distinguendo tra apertura a impianto fermo e apertura durante un ciclo di riscaldamento già avviato.
* **Come funziona:**
  * Ogni zona può associare uno o più `binary_sensor` (porte/finestre o gruppi esistenti), raccolti nell'entità diagnostica **`[SZH] Finestre <Zona>`**.
  * **Finestra aperta con riscaldamento fermo:** il termostato di zona viene messo immediatamente in **`OFF`** (inibito) finché almeno una finestra resta aperta. Alla chiusura di tutte le finestre, se lo spegnimento era dovuto all'inibizione, il termostato torna automaticamente in **`HEAT`**.
  * **Finestra aperta con riscaldamento attivo:** per evitare spegnimenti bruschi per un semplice ricambio d'aria, l'integrazione invia subito una notifica **`Warning`** e avvia un conto alla rovescia configurabile (**default `30 min`**):
    * Se le finestre vengono chiuse **prima della scadenza**, il timer viene annullato senza spegnere l'impianto (`INFO`).
    * Se allo scadere del timer la finestra è **ancora aperta**, il termostato passa in **`OFF`** e viene inviata una notifica di avvenuto spegnimento per finestra aperta.
  * **Spegnimento manuale prioritario:** se l'utente porta manualmente il termostato su `OFF` durante il conto alla rovescia o l'inibizione, la zona resta spenta anche quando la finestra verrà richiusa.
* **Dove si configura:** per ogni singola zona in **[Sezione 2 — Zone, Piani e Finestre](#2-zone-piani-e-finestre)** del menu Ingranaggio (abilitazione gruppo, elenco sensori, ritardo in minuti).

---

### 3.2 Controllo Esclusivo degli Switch

* **A cosa serve:** assicura che lo stato fisico del generatore e delle elettrovalvole rispecchi esclusivamente le decisioni di **Smart Zone Heating**, evitando conflitti con comandi accidentali o vecchie automazioni.
* **Come funziona:**
  * **Quando è ATTIVO (`ON`):**
    1. Gli switch fisici gestiti (generatore e valvole di zona) vengono nascosti automaticamente dalle dashboard standard di Home Assistant (`hidden_by: integration`).
    2. Se uno switch fisico viene commutato manualmente in modo difforme dallo stato calcolato, l'integrazione lo riporta istantaneamente allo stato previsto e registra l'intervento nel Registro Attività (`Debug`).
    3. Una finestra di tolleranza transitoria impedisce falsi ripristini mentre dispositivi Wi-Fi o Zigbee stanno confermando un comando appena inviato.
    4. Disattivando l'opzione o rimuovendo l'integrazione, tutti gli switch fisici vengono automaticamente resi nuovamente visibili.
  * **Quando è DISATTIVO (`OFF`):** gli switch restano visibili nelle dashboard e l'integrazione invia comandi solo al variare effettivo dello stato (*edge-triggered*).
* **Dove si configura:** in **[Sezione 4 — Sicurezza Idraulica e Protezione Switch](#4-sicurezza-idraulica-e-protezione-switch)** del menu Ingranaggio.

---

### 3.3 Tolleranze Termiche e Preset Fissi vs Temporanei

* **A cosa serve:** regola con precisione quando accendere e spegnere ciascuna zona condividendo preset globali univoci su tutto l'impianto senza che modifiche temporanee li sovrascrivano.
* **Come funziona:**
  * **Tolleranza freddo e caldo indipendenti (`0.0`–`2.0 °C`, passo `0.1 °C`, default `0.3 °C`):**
    * La zona **richiede calore** quando $T_{\text{attuale}} \le T_{\text{target}} - \text{Tolleranza Freddo}$ (o strettamente $< T_{\text{target}}$ se entrambe le tolleranze sono `0.0 °C`, evitando oscillazioni continue sul punto esatto).
    * La zona **smette di richiedere calore** quando $T_{\text{attuale}} \ge T_{\text{target}} + \text{Tolleranza Caldo}$.
  * **Preset globali dinamici (`1..10`) e `Fuori Casa`:** ogni preset (es. *Comfort 20.5 °C*, *Eco 19.0 °C*, *Notte 18.0 °C*) definisce un nome e una temperatura target fissa condivisa da tutte le zone. Creandone fino a 10, puoi differenziare liberamente gli scenari assegnandoli alle diverse stanze nel calendario settimanale.
  * **Override temporaneo (`Nessuno` / `none`) con scadenza configurabile:** alzando o abbassando manualmente i gradi dal cursore del termostato, il target viene aggiornato momentaneamente e il preset passa a **`Nessuno`**:
    * **Con durata impostata (`manual_override_minutes > 0`, default `180 min` / 3 ore):** la modifica manuale resta attiva **per tutta la durata impostata** (anche attraversando eventuali cambi fascia oraria nel frattempo), poi ripristina automaticamente il preset previsto in quel momento dalla programmazione oraria (oppure il preset precedente se la programmazione è disattivata) e registra una voce `Info`. Il tempo residuo è consultabile nel sensore diagnostico **`[SZH] Timer Modifica Manuale <Zona>`** e nella scheda **Panoramica**.
    * **Con durata a `0`:** l'override termina al primo cambio verso un blocco orario differente (o selezionando un preset manualmente / attivando *Fuori Casa* / spegnendo il termostato).
* **Dove si configura:** tolleranze, `Fuori Casa` globale, durata modifica manuale (`manual_override_minutes`) e creazione/modifica/rimozione dei preset in **[Sezione 1 — Impostazioni Generali e Preset Globali](#1-impostazioni-generali-e-preset-globali)**.

---

### 3.4 Programmazione Settimanale 7×48 e Pannello Laterale

* **A cosa serve:** offre un'unica interfaccia visuale per monitorare l'intero impianto e personalizzare gli orari piano per piano senza dover aprire impostazioni complesse.
* **Come funziona:**
  * All'avvio ogni zona riceve una programmazione settimanale iniziale predefinita (`07:00–22:00` primo preset, ore notturne ultimo preset configurato), subito modificabile.
  * Nel menu laterale di Home Assistant è disponibile il pannello dedicato **Smart Zone Heating** con due schede:
    * **Panoramica (`Overview`):** mostra stato del generatore, potenza in Watt, timer smaltimento residuo, eventuali alert sensori, selettori rapidi (*Attiva Termostati*, *Fuori Casa*, *Programmazione Oraria*) e card interattive per ogni zona (`+/- 0.5 °C`, preset rapidi, `HEAT/OFF`, stato valvola e finestre).
    * **Programmazione (`Schedule`):** griglia interattiva **Ore × Giorni** (`7 giorni × 48 blocchi da 30 min`) per piano. Permette di disegnare con il mouse assegnando qualsiasi **`Preset globale (1..10)`**, **`Fuori Casa`** o **`Spento`**, usare scorciatoie Feriali/Weekend, copiare la settimana da un piano all'altro o ripristinare i predefiniti.
  * **Blocchi `Spento` (`Off`):** portano temporaneamente in pausa la zona per quell'intervallo e la riattivano in `HEAT` al rientro in un preset attivo (a meno che l'utente non abbia impostato `OFF` manualmente). Rimuovendo un preset globale in uso, le relative caselle vengono impostate automaticamente su `Spento`.
  * **Continuità override manuale con timer `0`:** se la durata override manuale è impostata a `0` e due o più celle consecutive da `30 min` usano lo stesso preset (es. `Comfort` dalle `08:00` alle `12:00`), la modifica temporanea resta valida finché il blocco non cambia preset. Con durata attiva (default `180 min`), l'override dura invece sempre per i minuti impostati.
  * Tutte le modifiche nella griglia si salvano istantaneamente via WebSocket senza ricaricare l'integrazione ed è disponibile anche la Lovelace card auto-registrata **`custom:szh-schedule-card`** *(con modalità opzionale `view: overview`)*.
* **Dove si configura:** l'abilitazione globale si trova nei **Controlli** (`[SZH] Programmazione Oraria`) e nel pannello laterale; l'abilitazione per singolo piano è in **[Sezione 2](#2-zone-piani-e-finestre)** del menu Ingranaggio.

---

### 3.5 Gestione Anticipata (Orizzonte 1 Ora)

* **A cosa serve:** nei generatori a lenta risposta (come stufe idro o caldaie a biomassa), l'accensione da freddo richiede energia e tempo per portare in temperatura l'impianto. Questa funzione evita di accendere il generatore a ridosso di un calo programmato del target o di un passaggio a `Spento` entro la prossima ora, quando l'ambiente si trova già a un livello termico accettabile per il preset successivo.
* **Come funziona:**
  * Viene valutata **solo prima di avviare da freddo** una zona attualmente ferma con programmazione automatica attiva (non interviene mai per interrompere un ciclo già acceso, né durante un override manuale `Nessuno`).
  * Verifica la programmazione della zona nell'orizzonte della **prossima ora** (le prossime 2 caselle da `30 minuti`):
    1. **Passaggio a `Spento` (`Off`):** se entro 60 minuti la programmazione passa a `Spento`, l'avvio viene rimandato.
    2. **Passaggio a un target inferiore:** se entro 60 minuti il target scende, confronta la temperatura attuale con la soglia di accensione del preset imminente ($T_{\text{target\_futuro}} - \text{Tolleranza Freddo}$). Se la stanza è ancora sopra quella soglia ($T_{\text{attuale}} > T_{\text{target\_futuro}} - \text{Tolleranza Freddo}$), l'accensione viene evitata; se invece la temperatura è già scesa fino o sotto tale soglia, il riscaldamento parte normalmente.
  * **Condizione fondamentale — Generatore già acceso per un altro piano:** se un altro piano sta già tenendo attivo il generatore nello stesso momento, non esiste costo di accensione a freddo: la **Gestione Anticipata viene ignorata** e la zona richiede regolarmente il calore necessario.
  * **Tracciamento discreto:** quando un avvio viene evitato per questo motivo, l'integrazione registra una singola voce **`ℹ️ [INFO]`** al cambio di stato (senza ripetizioni ad ogni ciclo), lascia invariate tutte le regole sulle finestre aperte ed espone lo stato sui termostati e nelle card della **Panoramica**.
* **Dove si configura:** attivabile/disattivabile tramite un unico interruttore in **[Sezione 1a — Impianto, Tolleranze, Fuori Casa e Gestione Anticipata](#1a-impianto-tolleranze-fuori-casa-e-gestione-anticipata)** (`lookahead_enabled`, attivo di default).

```mermaid
flowchart TD
    Start(["Zona a riposo in HEAT (nessuna finestra aperta)"]) --> Demand{"T <= Target attuale - Tolleranza Freddo?"}
    Demand -- No --> Idle["Resta in attesa"]
    Demand -- Si --> Eligible{"Gestione Anticipata attiva e NO override manuale?"}
    Eligible -- No --> Ignite["Avvia richiesta calore"]
    Eligible -- Si --> OtherOn{"Generatore già acceso per un altro piano?"}
    OtherOn -- Si --> Ignite
    OtherOn -- No --> Look1h["Analizza programmazione prossima ora (2 blocchi)"]
    Look1h --> NextOff{"Arriva blocco Spento entro 1 ora?"}
    NextOff -- Si --> Defer["Rimanda avvio + 1 evento INFO"]
    NextOff -- No --> NextDrop{"Target futuro < attuale e T > Target futuro - Tolleranza?"}
    NextDrop -- Si --> Defer
    NextDrop -- No --> Ignite
```

| Situazione (`tolleranza freddo = 0.5 °C`) | Stato Piano 1 | Piano 2 (valutato) | Prossima ora Piano 2 | Esito |
| :--- | :--- | :--- | :--- | :--- |
| **Calo lieve imminente** | Inattivo | `16.4 °C` (Target `17.0 °C`) | `16.0 °C` | **Avvio rimandato** (`16.4 > 15.5 °C`, 1 `Info`) |
| **Ambiente sotto soglia futura** | Inattivo | `15.4 °C` (Target `17.0 °C`) | `16.0 °C` | **Avvia normalmente** (`15.4 <= 15.5 °C`) |
| **Altro piano già in riscaldamento** | **Attivo** | `16.4 °C` (Target `17.0 °C`) | `16.0 °C` o `Spento` | **Avvia normalmente** (generatore già acceso) |
| **Spegnimento imminente entro 1 ora** | Inattivo | `16.4 °C` (Target `17.0 °C`) | `Spento` | **Avvio rimandato** (`1 Info`) |
| **Regolazione manuale (`Nessuno`)** | Inattivo | Impostato a mano `18.0 °C` | Qualsiasi | **Avvia normalmente** (priorità all'utente) |

---

### 3.6 Ciclo Vita Generatore, Smaltimento Calore e Accensione Manuale

* **A cosa serve:** protegge l'impianto idraulico modellando lo stato reale della stufa o caldaia tramite assorbimento elettrico in Watt e timer di sicurezza.
* **Come funziona:**
  * **Fasi stimate (`[SZH] Generatore`):** l'integrazione traccia lo stato operativo lungo le fasi **`Spento` (`OFF`)**, **`In avvio` (`STARTING`)**, **`In funzione` (`RUNNING`)**, **`Smaltimento calore` (`STOPPING_COOLDOWN`)** e **`Acceso manualmente` (`MANUAL_OVERRIDE`)**.
  * **Smaltimento calore post-spegnimento (`cooldown_minutes`, default `60 min`):** quando l'ultima zona attiva raggiunge la temperatura target, l'integrazione spegne subito lo switch del generatore e mantiene aperta la **Valvola di smaltimento calore** designata secondo una regola unica guidata dal sensore Watt:
    * **Con sensore Watt configurato:** attende la finestra iniziale di stabilizzazione (`power_grace_seconds`, default `15 s`) e mantiene aperta la valvola finché i consumi superano la soglia. Appena il consumo scende sotto `power_threshold_watt`, **parte il countdown di `cooldown_minutes`** (`[SZH] Timer Smaltimento`): se prima dello scadere la stufa esegue una soffiatura/pulizia finale riportando i Watt sopra soglia, **il timer si azzera** restando in smaltimento (evitando falsi allarmi di accensione manuale e doppie manovre sulla valvola) e ripartirà a consumo rientrato sotto soglia. Allo scadere completo del timer chiude la valvola di sicurezza.
    * **Senza sensore Watt (o se il sensore diventa `unavailable`):** il countdown **`cooldown_minutes`** parte subito allo spegnimento del generatore (o al momento della perdita del sensore con avviso `Warning`) e chiude la valvola allo scadere.
    * **Continuità al riavvio / ricaricamento HA:** lo stato dello smaltimento attivo (`in_cooldown` e timestamp) viene ripristinato automaticamente tramite `[SZH] Generatore` (`RestoreEntity`) così un reload durante il raffreddamento non innesca falsi allarmi.
  * **Sicurezza accensione manuale:** se il generatore viene avviato dal pannello fisico mentre i termostati sono a riposo e il consumo supera la soglia in Watt, l'integrazione passa in **`MANUAL_OVERRIDE`**, apre automaticamente la **valvola di sicurezza dedicata** (che può coincidere o differire da quella di smaltimento) ed emette un **`Warning`**, richiudendo la valvola al rientro del consumo.
* **Dove si configura:** switch del generatore e parametri del sensore Watt in **[Sezione 3 — Generatore di Calore e Sensore Watt](#3-generatore-di-calore-e-sensore-watt)**; abilitazioni e valvole di smaltimento/sicurezza in **[Sezione 4 — Sicurezza Idraulica e Protezione Switch](#4-sicurezza-idraulica-e-protezione-switch)**.

---

### 3.7 Protezione Guasti, Fail-Safe e Home Assistant Repairs

* **A cosa serve:** evita falsi allarmi al riavvio di Home Assistant e mette in sicurezza l'impianto se un sensore di temperatura o una valvola smette di rispondere.
* **Come funziona:**
  * Dopo l'avvio di Home Assistant rispetta una breve finestra di assestamento iniziale affinché dispositivi Wi-Fi/Zigbee completino il caricamento.
  * I brevi cali momentanei di un sensore temperatura ambiente (`unavailable` inferiore a **5 secondi**) mantengono provvisoriamente l'ultima lettura valida evitando falsi micro-spegnimenti del generatore.
  * Se un sensore o attuatore critico resta `unavailable` o `unknown` oltre **5 secondi**:
    * La zona coinvolta sospende la richiesta di calore; se tutte le valvole richieste risultano indisponibili, l'accensione del generatore comune viene bloccata.
    * Il sensore binario **`[SZH] Problema Sensori`** passa a **`Problema`** elencando le entità interessate.
    * Viene aperta automaticamente una segnalazione nativa in **Impostazioni → Sistema → Riparazioni**, che si chiude da sola appena il dispositivo torna disponibile.
    * Dalla pagina Dispositivo è inoltre possibile scaricare il file JSON completo di **Diagnostica** (con eventuale servizio di notifica oscurato automaticamente).

---

### 3.8 Registro Attività (`SZH`) e Sistema di Notifiche

* **A cosa serve:** fornisce tracciabilità completa di ogni manovra e promemoria chiari per errori o avvisi critici, utilizzando sempre il **Friendly Name** delle entità al posto dell'`entity_id` grezzo.
* **Come funziona:**
  * **Registro Attività (`SZH`):** ogni variazione di valvole, generatore, termostati, finestre e controlli esclusivi conserva il contesto causale nativo di Home Assistant (così nella finestra dettagli si vede esattamente quale azione o sensore ha innescato l'evento).
  * **Livelli configurabili (`Off` → `Error` → `Warning` → `Info` → `Debug`):**
    * **`Error` (`🚨`):** entità critiche non disponibili (e relativo ripristino `✅ [OK]`).
    * **`Warning` (`⚠️`):** accensione manuale rilevata, finestra aperta mentre il riscaldamento è in corso, caduta in timer fallback durante lo smaltimento.
    * **`Info` (`ℹ️`):** accensioni/spegnimenti operativi di generatore e valvole, cambi modalità o preset, gestione anticipata, chiusura finestre.
    * **`Debug` (`🔧`):** ogni evento diagnostico di dettaglio e interventi di ripristino del Controllo Esclusivo.
  * **Ripetizione automatica promemoria:** opzionalmente re-invia a intervalli configurabili le notifiche di **`Error`** (default `10 min`) e **`Warning`** (default `30 min`) finché la condizione critica non viene risolta (impostare `0` per disabilitare la singola categoria).
  * **Canali automatici Companion App (`notify.mobile_app_*`):** quando il servizio selezionato è un dispositivo mobile, l'integrazione rileva automaticamente la piattaforma (Android / iOS) e applica canali, priorità e raggruppamenti dedicati (`group: smart-zone-heating`) senza interferire con servizi diversi come `persistent_notification`:
    | Evento / Livello | Android (`channel` / `importance`) | iOS (`interruption-level`) | Tag aggiornamento |
    | :--- | :--- | :--- | :--- |
    | **1ª notifica `Error` (`🚨`)** | `SZH Error` · `importance: high` · `priority: high` · `ttl: 0` | `time-sensitive` *(supera Focus/DND standard)* | `szh-error` |
    | **Promemoria `Error` (`🚨`)** | `SZH Info` · `importance: default` | `active` *(comportamento default)* | `szh-error-reminder` |
    | **`Recovery` (`✅`)** | `SZH Info` · `importance: default` | `active` *(comportamento default)* | `szh-recovery` |
    | **`Warning` (`⚠️`)** | `SZH Warning` · `importance: default` | `active` *(comportamento default)* | Per evento (`szh-window-*`, ecc.) |
    | **`Info` (`ℹ️`)** | `SZH Info` · `importance: default` | `active` *(comportamento default)* | — |
    | **`Debug` (`🔧`)** | `SZH Debug` · `importance: min` *(sempre silenzioso)* | `passive` *(sempre silenzioso)* | — |
* **Dove si configura:** in **[Sezione 5 — Notifiche e Promemoria](#5-notifiche-e-promemoria)** del menu Ingranaggio (oppure al Passo 4 del Wizard).

```text
⚠️[SZH] - accensione manuale rilevata -> apertura sicurezza Piano 1
[WARN] Status: Sensore Consumo Stufa (W) -> on,
[WARN] Reason: accensione manuale rilevata -> apertura sicurezza Piano 1
[WARN] Value: 120W >= 10W
```

---

## 4. Installazione e Aggiornamento

### Metodo 1: Tramite HACS (Consigliato)
1. Apri **HACS** in Home Assistant → menu in alto a destra → **Repository personalizzati** (*Custom repositories*).
2. Aggiungi `https://github.com/pasmimmo/ha-smart-zone-heating` scegliendo categoria **Integrazione** (*Integration*).
3. Scarica **Smart Zone Heating** (richiede **Home Assistant `>= 2026.12.2`**) e **riavvia Home Assistant**.

### Metodo 2: Installazione Manuale
1. Copia la cartella `custom_components/smart_zone_heating` dentro `/config/custom_components/smart_zone_heating`.
2. **Riavvia Home Assistant**.

> 🔄 **Aggiornamento da versioni `v1.x` o `v2.0.x`:** al primo riavvio dopo l'upgrade a `v2.1.0`, Home Assistant esegue automaticamente la migrazione nativa del ConfigEntry (`VERSION = 3`), convertendo eventuali vecchie fasce (`v1.x` o `v2.0`) in **preset globali (`1..10`)** senza perdere nomi né temperature per piano, costruendo il calendario settimanale `7×48` e mantenendo compatibili gli stati salvati dei termostati (`RestoreEntity`).

---

## 5. Wizard di Prima Configurazione

Vai in **Impostazioni → Dispositivi e servizi → Aggiungi integrazione** e cerca **Smart Zone Heating**:

### Wizard Passo 1: Configurazione Sistema e Preset
* **Nome dell'impianto** (es. *Riscaldamento Casa*), **Numero di preset globali** ($1 \dots 10$, default `3`), **Temperatura globale Fuori Casa** (`16.0 °C`) e **Numero di zone termiche** ($1 \dots 10$).
* **Tolleranza freddo / caldo (°C)** (`0.0`–`2.0 °C`, passo `0.1`, default `0.3 °C`).
* **Abilita programmazione oraria automatica** (inizializzata `07:00–22:00` con il primo preset / notturno con l'ultimo, personalizzabile dal pannello laterale).

### Wizard Passo 1b: Creazione Preset Globali
Ripetuto per ciascun preset richiesto ($1 \dots 10$):
* **Nome del preset** univoco (es. *Comfort*, *Eco*, *Notte*) e **Temperatura fissa (°C)**.

### Wizard Passo 2: Termostato e Finestre di Zona
Ripetuto per ciascuna zona configurata:
* **Nome zona**, **Switch valvola** e **Sensore di temperatura ambiente**.
* **Sensori finestre del piano** (multipli, opzionali) e **Ritardo spegnimento finestra aperta** (default `30 min`).

### Wizard Passo 3: Generatore, Smaltimento e Ciclo Vita
* Seleziona lo **switch del generatore comune**, il **Controllo Esclusivo**, la gestione dello **smaltimento calore** (valvola e timer paracadute), l'eventuale **sensore Watt** con soglia/attesa di stabilizzazione e la **sicurezza accensione manuale**.

### Wizard Passo 4: Notifiche Opzionali
* Scegli opzionalmente il servizio `notify.*`, il livello minimo e gli intervalli di ripetizione (puoi lasciare *Off* e configurarlo in qualsiasi momento dall'ingranaggio).

---

## 6. Pagina Dispositivo: Controlli e Diagnostica

Aprendo **Impostazioni → Dispositivi e servizi → Smart Zone Heating**, la pagina del dispositivo espone esclusivamente i **Controlli** operativi e la **Diagnostica** in sola lettura (tutte le impostazioni restano ordinate nel menu Ingranaggio):

### Controlli Quotidiani (`Controls`)
* **`[SZH] Termostato <Zona>` (`climate`):** modalità `Heat`/`Off`, tutti i preset globali condivisi + `Fuori Casa` e override temporaneo `Nessuno` (`none`).
* **`[SZH] Attiva Termostati` (`switch`):** accensione/spegnimento generale sincronizzato con i termostati di zona.
* **`[SZH] Fuori Casa` (`switch`):** attiva/disattiva la temperatura `Fuori Casa` su tutte le zone.
* **`[SZH] Programmazione Oraria` (`switch`):** abilita o sospende la programmazione oraria gestita nel pannello laterale **Smart Zone Heating**.

### Diagnostica Live (`Diagnostics`)

| Entità | Tipo | Informazione visualizzata |
| :--- | :--- | :--- |
| **`[SZH] Stato Sistema`** | `sensor` | Stato sintetico corrente (*Inattivo*, *Riscaldamento: ...*, *Smaltimento: ...*, *Accensione manuale: ...*, *Problema: ...*). |
| **`[SZH] Problema Sensori`** | `binary_sensor` | `OK` se tutto risponde correttamente; `Problema` in caso di entità non disponibili (elencate negli attributi). |
| **`[SZH] Timer Smaltimento`** | `sensor` | Minuti residui del timer di chiusura valvola *(parte sotto soglia Watt se il sensore consumi è attivo, altrimenti allo spegnimento; visibile se smaltimento abilitato)*. |
| **`[SZH] Generatore`** | `sensor` | Fase operativa live (`Spento`, `In avvio`, `In funzione`, `Smaltimento calore`, `Acceso manualmente`, `ON`, `Indisponibile`). |
| **`[SZH] Consumo Generatore`** | `sensor` | Potenza istantanea in **`W`** *(visibile quando il monitoraggio via Watt è attivo)*. |
| **`[SZH] Temperatura <Zona>`** | `sensor` | Temperatura live in **`°C`** letta dal sensore associato al piano. |
| **`[SZH] Valvola <Zona>`** | `sensor` | Stato valvola (`ON` / `OFF` / `Indisponibile`) ed eventuale motivo di apertura forzata negli attributi. |
| **`[SZH] Timer Modifica Manuale <Zona>`** | `sensor` | Minuti residui della modifica manuale temporanea della temperatura su quella zona (`0` quando inattiva; *visibile con durata `> 0`*). |
| **`[SZH] Finestre <Zona>`** | `binary_sensor` | Stato aggregato del gruppo finestre del piano (`Aperta`/`Chiusa`), con timer residuo e stato di inibizione *(visibile se configurati sensori finestra)*. |

---

## 7. Configurazione Impianto (Menu Ingranaggio — 5 Sezioni)

Cliccando sull'icona dell'**ingranaggio (`Configura`)** nella pagina del dispositivo si accede a un menu diretto diviso per tema in **5 sezioni** che si applicano istantaneamente senza dover ricreare l'integrazione:

### 1. Impostazioni Generali e Preset Globali
La Sezione 1 apre il sottomenu dedicato alle impostazioni condivise su tutto l'impianto:

#### 1a. Impianto, Tolleranze, Fuori Casa e Gestione Anticipata
* **Nome dell'impianto** (`system_name`): aggiorna titolo dispositivo e integrazione.
* **Temperatura globale Fuori Casa (°C)** (`temp_away`): temperatura condivisa da tutte le zone quando `Fuori Casa` è attivo.
* **Tolleranza freddo / caldo (°C)** (`cold_tolerance`, `hot_tolerance`): margini termici di avvio e arresto.
* **Abilita Gestione Anticipata (prossima ora)** (`lookahead_enabled`): attiva/disattiva la prevenzione avvii da freddo descritta in [3.5](#35-gestione-anticipata-orizzonte-1-ora).
* **Durata modifica manuale temperatura (minuti)** (`manual_override_minutes`, default `180 min`): definisce per quanti minuti resta attiva una temperatura impostata manualmente prima di tornare alla programmazione (`0` = termina al cambio fascia).

#### 1b. Gestione Preset Globali (1–10)
Gestisci dinamicamente i preset condivisi su tutto l'impianto: seleziona un preset esistente per modificarne **nome** e **temperatura fissa**, aggiungi un nuovo preset (**`➕ Aggiungi un nuovo preset`**, fino a `10`) oppure rimuovilo (**`🗑️ Rimuovi un preset`**, mantenendone almeno `1`; le caselle calendario che lo usavano passano automaticamente a `Spento`).

### 2. Zone, Piani e Finestre
Seleziona la zona da modificare oppure scegli **`➕ Aggiungi nuovo piano / zona`** / **`🗑️ Rimuovi un piano / zona`** (con pulizia automatica del registro entità e riallineamento delle valvole di smaltimento/sicurezza):
* **Hardware zona:** nome del piano, switch valvola e sensore temperatura (escludendo automaticamente i sensori specchio `[SZH]`).
* **Programmazione di zona:** abilita/disabilita il calendario settimanale per il singolo piano (i preset orari si disegnano dal pannello laterale).
* **Gruppo Finestre:** abilitazione, selezione multipla sensori `binary_sensor` e ritardo spegnimento a riscaldamento acceso.

### 3. Generatore di Calore e Sensore Watt
* **Generatore di calore comune** (`heater_entity`): switch relè / contatto pulito del generatore.
* **Abilita monitoraggio generatore via Watt** (`use_power_sensor`): abilita la stima ciclo vita via potenza elettrica.
* **Sensore potenza generatore (Watt)** (`power_sensor`): sensore Watt associato *(obbligatorio quando il monitoraggio Watt è attivo)*.
* **Soglia funzionamento (W)** (`power_threshold_watt`, default `10 W`) e **Attesa stabilizzazione (s)** (`power_grace_seconds`, default `15 s`).

### 4. Sicurezza Idraulica e Protezione Switch
* **Gestisci smaltimento calore residuo** (`cooldown_enabled`), **Valvola di smaltimento** (`cooldown_zone_id`) e **Timer chiusura valvola (minuti)** (`cooldown_minutes`, default `60 min` — parte sotto soglia Watt se il sensore potenza è attivo, altrimenti allo spegnimento del generatore).
* **Attiva rilevamento accensione manuale** (`manual_safety_enabled`) e **Valvola sicurezza accensione manuale** (`manual_safety_zone_id`) *(richiede monitoraggio Watt attivo in Sezione 3)*.
* **Controllo esclusivo degli switch** (`exclusive_control`): occultamento switch fisici e ripristino modifiche non autorizzate.

### 5. Notifiche e Promemoria
* **Servizio notifiche (`notify.*`)** (`notify_service`) e **Livello minimo notifiche** (`notify_level`: `Off`, `Error`, `Warning`, `Info`, `Debug`).
* **Ripeti notifiche finché non risolte** (`notify_repeat_enabled`) con intervalli separati per **Errori / Problemi** (`default 10 min`) e **Warning** (`default 30 min`).

---

## 8. Sviluppo e Test in Locale

Nella cartella isolata [`.dev-tools/`](../.dev-tools/README.md) *(non scaricata da HACS sulle istanze utente)* è disponibile l'ambiente Docker su **Home Assistant 2026.12.2** (Python 3.14):

```powershell
# Compilazione, Ruff linter e suite completa di test end-to-end
docker compose -f .dev-tools/docker-compose.test.yml run --rm test-runner

# Istanza live sandbox su http://localhost:8123 con entità simulate
docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox up -d ha-sandbox
docker restart ha-smart-zone-test   # ricarica rapida dopo le modifiche
docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox down
```
