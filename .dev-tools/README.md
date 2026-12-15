# 🛠️ Smart Zone Heating — Ambiente di Sviluppo e Test (`.dev-tools/`)

> **Nota HACS:** Quando un utente installa **Smart Zone Heating** tramite HACS, viene scaricata sulla sua istanza Home Assistant **esclusivamente** la cartella [`custom_components/smart_zone_heating/`](../custom_components/smart_zone_heating). Tutto il contenuto di `.dev-tools/` resta unicamente nel repository GitHub per lo sviluppo e i test, senza mai finire sull'istanza dell'utente finale.

---

## 1. Eseguire i Test Automatici e i Controlli di Qualità (`pytest` + `ruff`)

Tutti i test automatici girano in un container isolato con **Python 3.14.10** e **Home Assistant 2026.12.2** (`pytest-homeassistant==2026.12.2`, `pytest-cov` + `ruff==0.17.4`), senza sporcare il sistema operativo host (e vengono eseguiti automaticamente anche su GitHub Actions tramite `.github/workflows/sonar.yml` caricando `coverage.xml` su SonarCloud):

```powershell
docker compose -f .dev-tools/docker-compose.test.yml run --rm test-runner
```

Il comando esegue in sequenza:
1. Verifica sintattica bytecode (`python3 -m py_compile custom_components/smart_zone_heating/*.py`).
2. Analisi statica e linting con **Ruff** (`ruff check --select E,F,W --ignore E501`).
3. **Scenari di test end-to-end con coverage** (`pytest -c .dev-tools/pytest.ini .dev-tools/tests --cov=custom_components/smart_zone_heating --cov-report=term-missing -v`):
   - `test_config_flow.py`: Wizard completo (preset globali `1..10`, zone semplificate, notifiche opzionali), tutte le **5 sezioni tematiche del menu Ingranaggio** (`1. general_settings` -> `system_settings` / `presets_select` add/edit/remove, `2. zones_select`, `3. generator_power`, `4. plant_safety`, `5. notifications`), validazione dipendenza Watt su sicurezza manuale, migrazione automatica `v1.x`/`v2.0 -> v2.1.0` (`async_migrate_entry`) e pulizia entità obsolete.
   - `test_smart_management.py`: **Gestione Anticipata (1 ora / prossime 2 caselle)**: skip con notifica `Info` anti-spam quando nella prossima ora arriva `Spento` o un target inferiore già coperto (es. `16.4 > 16.0 - 0.5`), accensione regolare se la stufa è già accesa per un altro piano, invarianza regole finestre, bypass `PRESET_NONE` e toggle ON/OFF in Sezione 1a del menu Ingranaggio.
   - `test_weekly_schedule.py`: Matrice settimanale 7×48 (`30 min`) per zona, preset globali dinamici `1..10`, blocchi `Spento`/`Fuori Casa`, continuità override `PRESET_NONE` nello stesso blocco, ripristino predefinito ed endpoint WebSocket (`get_schedule`, `set_schedule`, `set_schedule_enabled`, inclusa telemetria live Overview).
   - `test_diagnostics_repairs_and_zones.py`: Export `diagnostics.py` (con redazione), issue `Repairs` su entità indisponibili e pulizia automatica al ripristino, aggiunta e rimozione dinamica zone/piani in Sezione 2 e regressione reload post-avvio (`EVENT_HOMEASSISTANT_STARTED`).
   - `test_thermostat_and_hydraulics.py`: Tolleranze caldo/freddo asimmetriche e `0.0 °C`, handover tra piani, priorità idraulica (*apri valvola $\rightarrow$ accendi generatore* e *spegni generatore $\rightarrow$ chiudi valvola*), blocco sicurezza su valvola `unavailable`.
   - `test_generator_lifecycle_and_safety.py`: Macchina a stati **Stima ciclo vita generatore** (`OFF` $\rightarrow$ `STARTING` $\rightarrow$ `RUNNING` $\rightarrow$ `STOPPING_COOLDOWN` $\rightarrow$ `OFF`), fallback a timer se il sensore Watt cade, accensione manuale (`MANUAL_OVERRIDE`).
   - `test_schedule_away_and_restore.py`: Preset globali `1..10` condivisi, preset fissi vs override temporaneo (`PRESET_NONE`), Fuori Casa globale, persistenza stati al riavvio (`RestoreEntity`), Controllo Esclusivo, formato notifiche `[SZH]` (`Info`) e ripetizione periodica Error/Warning finché non risolti.
   - `test_window_groups.py`: Gruppi dinamici sensori finestre per piano, inibizione immediata a riscaldamento spento, notifica `Warning` + spegnimento temporizzato (`30 min`) a riscaldamento acceso, annullamento timer alla chiusura e mancata riaccensione automatica dopo `OFF` manuale.

Per eseguire un singolo file o test specifico:
```powershell
docker compose -f .dev-tools/docker-compose.test.yml run --rm test-runner pytest -c .dev-tools/pytest.ini .dev-tools/tests/test_thermostat_and_hydraulics.py -v
```

---

## 2. Avviare l'Istanza Home Assistant Live per Test da Browser (`http://localhost:8123`)

Per provare manualmente l'integrazione da Chrome con dispositivi finti già pronti (3 switch + 2 sensori temperatura + 1 sensore Watt definiti in [`sandbox/config/configuration.yaml`](sandbox/config/configuration.yaml)):

```powershell
# Avvia Home Assistant 2026.12.2 in background su http://localhost:8123
docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox up -d ha-sandbox
```

### Modificare il codice e ricaricare al volo
La cartella [`custom_components/smart_zone_heating`](../custom_components/smart_zone_heating) è montata direttamente dentro il container:
1. Modifica qualsiasi file Python in `custom_components/smart_zone_heating/`.
2. Riavvia il container per caricare le modifiche:
   ```powershell
   docker restart ha-smart-zone-test
   ```
3. Per fermare l'istanza live quando hai finito:
   ```powershell
   docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox down
   ```
4. Per resettare completamente il database dell'istanza live (mantenendo solo `configuration.yaml`):
   ```powershell
   docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox down
   Get-ChildItem -Path .dev-tools\sandbox\config -Force | Where-Object { $_.Name -ne "configuration.yaml" } | Remove-Item -Recurse -Force
   ```
