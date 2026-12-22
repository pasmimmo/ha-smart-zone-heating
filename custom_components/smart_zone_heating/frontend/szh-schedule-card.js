const CARD_TAG = "szh-schedule-card";
const PANEL_TAG = "szh-schedule-panel";
const EDITOR_TAG = "szh-schedule-editor";
const OVERVIEW_TAG = "szh-overview-view";
const WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const SLOTS_PER_DAY = 48;

const SPECIAL_PRESET_META = {
  away: { color: "#3a6f92", text: "#ffffff" },
  off: { color: "#64748b", text: "#ffffff" },
  fallback: { color: "#c2520e", text: "#ffffff" },
};

const TRANSLATION_PAIRS = {
  title: ["Programmazione Settimanale", "Weekly Schedule"],
  loading: ["Caricamento programmazione...", "Loading schedule..."],
  empty: ["Nessuna istanza Smart Zone Heating configurata.", "No Smart Zone Heating instance found."],
  days: {
    mon: ["Lun", "Mon"],
    tue: ["Mar", "Tue"],
    wed: ["Mer", "Wed"],
    thu: ["Gio", "Thu"],
    fri: ["Ven", "Fri"],
    sat: ["Sab", "Sat"],
    sun: ["Dom", "Sun"],
  },
  away: ["Fuori Casa", "Away"],
  off: ["Spento", "Off"],
  globalSchedule: ["Programmazione oraria globale", "Global schedule"],
  zoneSchedule: ["Attiva su questo piano", "Active for this floor"],
  brushLabel: [
    "Seleziona preset da applicare (click o trascina col mouse):",
    "Select preset brush (click or mouse-drag cells):",
  ],
  dayHint: ["Clicca un giorno per riempirlo", "Click day name to fill entire day"],
  fillDayPrefix: ["Riempi tutto", "Fill"],
  sourceDay: ["Copia da:", "Copy from:"],
  applyWeekdays: ["Applica a Feriali (Lun-Ven)", "Apply to Weekdays (Mon-Fri)"],
  applyWeekend: ["Applica a Weekend (Sab-Dom)", "Apply to Weekend (Sat-Sun)"],
  applyAllDays: ["Tutti i giorni", "All 7 days"],
  copyFromZone: ["Copia da altro piano...", "Copy from floor..."],
  applyAllZones: ["Applica a tutti i piani", "Apply to all floors"],
  resetBase: ["Ripristina predefinito", "Reset to default"],
  save: ["Salva", "Save"],
  discard: ["Annulla", "Discard"],
  unsaved: ["Modifiche non salvate", "Unsaved changes"],
  savedOk: ["Programmazione settimanale salvata.", "Weekly schedule saved."],
  resetOk: [
    "Ripristinata programmazione predefinita (07:00-22:00 / Notte).",
    "Reset schedule to default preset timetable.",
  ],
  saveErr: ["Errore nel salvataggio della programmazione.", "Failed to save schedule."],
  currentPrefix: ["Attuale:", "Now:"],
  hvacOff: ["OFF", "OFF"],
  disabledTag: ["Pausa", "Paused"],
  tabOverview: ["Panoramica", "Overview"],
  tabSchedule: ["Programmazione", "Schedule"],
  generatorOn: ["Generatore ON", "Generator ON"],
  generatorOff: ["Generatore OFF", "Generator OFF"],
  cooldownRemaining: ["Smaltimento:", "Dissipation:"],
  cooldownWaitingWatt: ["Smaltimento: attesa < soglia", "Cooldown: waiting < threshold"],
  problemBanner: [
    "Attenzione sensori / dispositivi non disponibili:",
    "Unavailable devices / sensors:",
  ],
  masterToggle: ["Abilita Termostati", "Enable Thermostats"],
  awayToggle: ["Fuori Casa", "Away Mode"],
  scheduleToggle: ["Programmazione Oraria", "Weekly Schedule"],
  heatingBadge: ["Riscaldamento", "Heating"],
  cooldownBadge: ["Smaltimento", "Cooldown"],
  manualSafetyBadge: ["Sicurezza manuale", "Manual safety"],
  idleBadge: ["In attesa", "Idle"],
  offBadge: ["Spento", "Off"],
  valveOpen: ["Valvola aperta", "Valve open"],
  valveClosed: ["Valvola chiusa", "Valve closed"],
  currentTemp: ["Ambiente", "Room"],
  targetTemp: ["Target", "Target"],
  manualOverride: ["Manuale", "Manual"],
  winClosed: ["Finestre chiuse", "Windows closed"],
  winOpenPaused: ["Finestra aperta (spento)", "Window open (off)"],
  winOpenCountdown: ["Finestra aperta", "Window open"],
  scheduleActive: ["Programmazione attiva", "Schedule active"],
  schedulePaused: ["Pausa da preset Spento", "Paused by OFF preset"],
  scheduleDisabled: ["Programmazione zona OFF", "Floor schedule OFF"],
  editScheduleBtn: ["Modifica orari →", "Edit hours →"],
  hvacHeat: ["HEAT", "HEAT"],
  lookaheadChip: ["Gestione Anticipata", "Lookahead 1h"],
  lookaheadBadge: ["Saltata (prossima ora)", "Skipped (next 1h)"],
  actionErr: ["Errore invio comando:", "Failed to send command:"],
};

function buildLocaleDict(source, langIdx) {
  const out = {};
  for (const [key, val] of Object.entries(source)) {
    out[key] = Array.isArray(val) ? val[langIdx] : buildLocaleDict(val, langIdx);
  }
  return out;
}

const I18N = {
  it: buildLocaleDict(TRANSLATION_PAIRS, 0),
  en: buildLocaleDict(TRANSLATION_PAIRS, 1),
};

function getLangStrings(hass) {
  const lang = String(hass?.language || "it").toLowerCase();
  return lang.startsWith("it") ? I18N.it : I18N.en;
}

function formatSlotRange(idx) {
  const startMin = idx * 30;
  const endMin = startMin + 30;
  const fmt = (mins) => {
    const h = Math.floor(mins / 60) % 24;
    const m = mins % 60;
    return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
  };
  return `${fmt(startMin)}-${endMin === 1440 ? "24:00" : fmt(endMin)}`;
}

function cloneWeekly(weekly, defaultBrush = "preset_1") {
  const out = {};
  for (const day of WEEKDAYS) {
    out[day] = Array.isArray(weekly?.[day])
      ? [...weekly[day]]
      : new Array(SLOTS_PER_DAY).fill(defaultBrush);
  }
  return out;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function formatTempC(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "--.-°C";
  }
  return `${Number(value).toFixed(1)}°C`;
}

function computeTrackedSignature(hass, entry) {
  const states = hass?.states;
  if (!states) return "";
  const tracked = entry?.tracked_entity_ids;
  if (Array.isArray(tracked) && tracked.length > 0) {
    return tracked
      .map((eid) => `${eid}:${states[eid]?.last_updated || ""}`)
      .toSorted((a, b) => a.localeCompare(b))
      .join("|");
  }
  const parts = [];
  for (const [eid, st] of Object.entries(states)) {
    const attrs = st?.attributes || {};
    const isZoneClimate =
      eid.startsWith("climate.") && attrs.active_preset_key !== undefined;
    const isScheduleSwitch =
      eid.includes("programmazione_oraria") || eid.includes("schedule_enabled");
    if (isZoneClimate || isScheduleSwitch) {
      parts.push(`${eid}:${st.last_updated}`);
    }
  }
  return parts.toSorted((a, b) => a.localeCompare(b)).join("|");
}

function formatErrorMessage(err, fallbackText) {
  const detail = err?.message ? ` (${err.message})` : "";
  return `${fallbackText}${detail}`;
}

const EDITOR_STYLES = `
:host {
  display: block;
  font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif);
  color: var(--primary-text-color);
}
.card {
  background: var(--ha-card-background, var(--card-background-color, #fff));
  border-radius: var(--ha-card-border-radius, 12px);
  border: 1px solid var(--ha-card-border-color, var(--divider-color, #e2e8f0));
  box-shadow: var(--ha-card-box-shadow, none);
  padding: 16px;
}
.header-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.title-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.title {
  font-size: 1.2rem;
  font-weight: 600;
}
.badge {
  font-size: 0.75rem;
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--secondary-background-color, rgba(127,127,127,0.14));
  color: var(--secondary-text-color);
}
.badge.custom {
  background: rgba(14, 165, 233, 0.16);
  color: var(--primary-color, #0284c7);
}
.toggles-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
}
.toggle-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 0.85rem;
  cursor: pointer;
  user-select: none;
}
.tabs-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}
.zone-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.tab-btn {
  padding: 6px 12px;
  border-radius: 8px;
  border: 1px solid var(--divider-color, #cbd5e1);
  background: transparent;
  color: var(--primary-text-color);
  cursor: pointer;
  font-size: 0.88rem;
  font-weight: 500;
}
.tab-btn.active {
  background: var(--primary-color, #03a9f4);
  color: var(--text-primary-color, #fff);
  border-color: var(--primary-color, #03a9f4);
}
.live-status {
  font-size: 0.84rem;
  color: var(--secondary-text-color);
}
.palette-box {
  margin-bottom: 12px;
}
.palette-label {
  font-size: 0.8rem;
  color: var(--secondary-text-color);
  margin-bottom: 6px;
}
.palette-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.brush-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 11px;
  border-radius: 999px;
  border: 2px solid transparent;
  cursor: pointer;
  font-size: 0.84rem;
  font-weight: 600;
  transition: transform 0.1s ease, box-shadow 0.1s ease;
}
.brush-btn.selected {
  border-color: var(--primary-text-color, #000);
  box-shadow: 0 0 0 2px rgba(255,255,255,0.6) inset;
  transform: translateY(-1px);
}
.grid-scroll {
  overflow-x: auto;
  border: 1px solid var(--divider-color, #e2e8f0);
  border-radius: 8px;
  margin-bottom: 12px;
}
.grid-table {
  border-collapse: collapse;
  width: 100%;
  min-width: 780px;
  user-select: none;
}
.grid-table th {
  font-size: 0.72rem;
  font-weight: 600;
  color: var(--secondary-text-color);
  padding: 4px 1px;
  border-bottom: 1px solid var(--divider-color, #e2e8f0);
  border-left: 1px solid rgba(127,127,127,0.18);
  text-align: center;
}
.grid-table th.corner {
  border-left: none;
  min-width: 52px;
  position: sticky;
  left: 0;
  background: var(--ha-card-background, var(--card-background-color, #fff));
  z-index: 2;
}
.day-cell {
  position: sticky;
  left: 0;
  background: var(--ha-card-background, var(--card-background-color, #fff));
  z-index: 1;
  font-size: 0.82rem;
  font-weight: 600;
  padding: 4px 8px;
  text-align: left;
  border-top: 1px solid var(--divider-color, #e2e8f0);
  border-right: 1px solid var(--divider-color, #e2e8f0);
  cursor: pointer;
  white-space: nowrap;
}
.day-cell.today {
  color: var(--primary-color, #03a9f4);
}
.slot-cell {
  height: 26px;
  min-width: 15px;
  padding: 0;
  border-top: 1px solid rgba(127,127,127,0.18);
  cursor: crosshair;
  transition: filter 0.08s ease;
}
.slot-cell.hour-start {
  border-left: 1px solid rgba(127,127,127,0.28);
}
.slot-cell.half-hour {
  border-left: 1px dashed rgba(127,127,127,0.16);
}
.slot-cell.now-cell {
  outline: 2px solid var(--primary-text-color, #111);
  outline-offset: -2px;
  z-index: 1;
  position: relative;
}
.slot-cell:hover {
  filter: brightness(1.12);
}
.toolbar-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.tools-group, .save-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.btn {
  padding: 6px 10px;
  border-radius: 8px;
  border: 1px solid var(--divider-color, #cbd5e1);
  background: var(--secondary-background-color, rgba(127,127,127,0.1));
  color: var(--primary-text-color);
  cursor: pointer;
  font-size: 0.82rem;
  font-weight: 500;
}
.btn:hover:not(:disabled) {
  filter: brightness(0.95);
}
.btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.btn.primary {
  background: var(--primary-color, #03a9f4);
  color: var(--text-primary-color, #fff);
  border-color: var(--primary-color, #03a9f4);
}
select.select-input {
  padding: 5px 8px;
  border-radius: 8px;
  border: 1px solid var(--divider-color, #cbd5e1);
  background: var(--card-background-color, #fff);
  color: var(--primary-text-color);
  font-size: 0.82rem;
}
.status-msg {
  margin-top: 8px;
  font-size: 0.83rem;
  min-height: 1.1em;
}
.status-msg.warn {
  color: var(--warning-color, #d97706);
}
.status-msg.ok {
  color: var(--success-color, #16a34a);
}
.status-msg.err {
  color: var(--error-color, #dc2626);
}
`;

class SzhScheduleEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._config = {};
    this._entry = null;
    this._selectedZoneId = null;
    this._activeBrush = "preset_1";
    this._sourceDay = "mon";
    this._draftWeekly = null;
    this._dirty = false;
    this._saving = false;
    this._painting = false;
    this._fetching = false;
    this._lastHassSig = "";
    this._feedback = { kind: "", text: "" };
    this._boundPointerUp = () => {
      this._painting = false;
    };
  }

  connectedCallback() {
    window.addEventListener("pointerup", this._boundPointerUp);
  }

  disconnectedCallback() {
    window.removeEventListener("pointerup", this._boundPointerUp);
  }

  setConfig(config) {
    const prevEntry = this._config?.entry_id;
    this._config = config || {};
    if (this._config.zone_id && !this._dirty) {
      this._selectedZoneId = this._config.zone_id;
      const activeZone = this._getActiveZone();
      const firstPresetId = this._entry?.presets?.[0]?.id || "preset_1";
      if (activeZone) this._draftWeekly = cloneWeekly(activeZone.weekly_schedule, firstPresetId);
    }
    if (this._config.entry_id && prevEntry && this._config.entry_id !== prevEntry) {
      this._dirty = false;
      this._entry = null;
      void this._fetchSchedule();
    }
    this._render();
  }

  set hass(hass) {
    const firstLoad = !this._hass && Boolean(hass);
    this._hass = hass;
    const sig = this._computeSzhSignature(hass);
    if (firstLoad || (!this._dirty && !this._saving && sig !== this._lastHassSig)) {
      this._lastHassSig = sig;
      void this._fetchSchedule();
    } else if (!this._entry) {
      this._render();
    }
  }

  _computeSzhSignature(hass) {
    return computeTrackedSignature(hass, this._entry);
  }

  _setRequestError(err, fallbackText) {
    this._feedback = {
      kind: "err",
      text: formatErrorMessage(err, fallbackText),
    };
  }

  async _fetchSchedule() {
    if (!this._hass || this._fetching) return;
    this._fetching = true;
    try {
      const msg = { type: "smart_zone_heating/get_schedule" };
      if (this._config.entry_id) {
        msg.entry_id = this._config.entry_id;
      }
      const resp = await this._hass.connection.sendMessagePromise(msg);
      const entries = resp?.entries || [];
      this._entry = entries[0] || null;
      if (this._entry?.zones?.length) {
        this._sourceDay = this._entry.current_weekday || "mon";
        const validIds = new Set([
          ...(this._entry.presets || []).map((p) => p.id),
          "away",
          "off",
        ]);
        const firstPresetId = this._entry.presets?.[0]?.id || "preset_1";
        if (!validIds.has(this._activeBrush)) {
          this._activeBrush = firstPresetId;
        }
        const validZone = this._entry.zones.some(
          (z) => z.zone_id === this._selectedZoneId
        );
        if (!validZone) {
          this._selectedZoneId = this._entry.zones[0].zone_id;
        }
        if (!this._dirty) {
          const activeZone = this._getActiveZone();
          this._draftWeekly = activeZone
            ? cloneWeekly(activeZone.weekly_schedule, firstPresetId)
            : null;
        }
      }
    } catch (err) {
      this._setRequestError(err, getLangStrings(this._hass).saveErr);
    } finally {
      this._fetching = false;
      this._render();
    }
  }

  _getActiveZone() {
    if (!this._entry?.zones?.length) return null;
    return (
      this._entry.zones.find((z) => z.zone_id === this._selectedZoneId) ||
      this._entry.zones[0]
    );
  }

  _selectZone(zoneId) {
    if (this._dirty) {
      const t = getLangStrings(this._hass);
      this._feedback = { kind: "warn", text: t.unsaved };
    } else {
      this._feedback = { kind: "", text: "" };
    }
    this._selectedZoneId = zoneId;
    const zone = this._getActiveZone();
    const firstPresetId = this._entry?.presets?.[0]?.id || "preset_1";
    this._draftWeekly = zone ? cloneWeekly(zone.weekly_schedule, firstPresetId) : null;
    this._dirty = false;
    this._render();
  }

  _paintCell(day, idx) {
    if (!this._draftWeekly?.[day]) return;
    if (this._draftWeekly[day][idx] === this._activeBrush) return;
    this._draftWeekly[day][idx] = this._activeBrush;
    this._dirty = true;
    this._sourceDay = day;
    this._feedback = { kind: "warn", text: getLangStrings(this._hass).unsaved };
    const cell = this.shadowRoot?.querySelector(
      `td[data-day="${day}"][data-idx="${idx}"]`
    );
    if (cell) {
      cell.style.background = this._presetMeta(this._activeBrush).color;
    }
    this._updateFooterButtons();
  }

  _fillDay(day) {
    if (!this._draftWeekly?.[day]) return;
    this._draftWeekly[day] = new Array(SLOTS_PER_DAY).fill(this._activeBrush);
    this._dirty = true;
    this._sourceDay = day;
    this._feedback = { kind: "warn", text: getLangStrings(this._hass).unsaved };
    this._render();
  }

  _copyDayToTargets(targetDays) {
    if (!this._draftWeekly?.[this._sourceDay]) return;
    const pattern = [...this._draftWeekly[this._sourceDay]];
    for (const day of targetDays) {
      this._draftWeekly[day] = [...pattern];
    }
    this._dirty = true;
    this._feedback = { kind: "warn", text: getLangStrings(this._hass).unsaved };
    this._render();
  }

  _copyFromZone(sourceZoneId) {
    if (!sourceZoneId || !this._entry) return;
    const src = this._entry.zones.find((z) => z.zone_id === sourceZoneId);
    if (!src) return;
    const firstPresetId = this._entry?.presets?.[0]?.id || "preset_1";
    this._draftWeekly = cloneWeekly(src.weekly_schedule, firstPresetId);
    this._dirty = true;
    this._feedback = { kind: "warn", text: getLangStrings(this._hass).unsaved };
    this._render();
  }

  async _saveSchedule(applyToAll = false, resetBase = false) {
    if (!this._hass || !this._entry || !this._selectedZoneId || this._saving) {
      return;
    }
    const t = getLangStrings(this._hass);
    this._saving = true;
    this._render();
    try {
      const updated = await this._hass.connection.sendMessagePromise({
        type: "smart_zone_heating/set_schedule",
        entry_id: this._entry.entry_id,
        zone_id: this._selectedZoneId,
        weekly_schedule: resetBase ? null : this._draftWeekly,
        apply_to_all: applyToAll,
      });
      this._entry = updated;
      const zone = this._getActiveZone();
      const firstPresetId = this._entry?.presets?.[0]?.id || "preset_1";
      this._draftWeekly = zone ? cloneWeekly(zone.weekly_schedule, firstPresetId) : null;
      this._dirty = false;
      this._feedback = { kind: "ok", text: resetBase ? t.resetOk : t.savedOk };
      this.dispatchEvent(new CustomEvent("szh-refresh", { bubbles: true, composed: true }));
    } catch (err) {
      this._setRequestError(err, t.saveErr);
    } finally {
      this._saving = false;
      this._render();
    }
  }

  async _toggleScheduleEnabled(enabled, zoneId = null) {
    if (!this._hass || !this._entry) return;
    try {
      const msg = {
        type: "smart_zone_heating/set_schedule_enabled",
        entry_id: this._entry.entry_id,
        enabled,
      };
      if (zoneId) msg.zone_id = zoneId;
      this._entry = await this._hass.connection.sendMessagePromise(msg);
      this.dispatchEvent(new CustomEvent("szh-refresh", { bubbles: true, composed: true }));
    } catch (err) {
      this._setRequestError(err, getLangStrings(this._hass).saveErr);
    } finally {
      this._render();
    }
  }

  _presetMeta(key) {
    if (key === "away") return SPECIAL_PRESET_META.away;
    if (key === "off") return SPECIAL_PRESET_META.off;
    const preset = this._entry?.presets?.find((p) => p.id === key);
    if (preset) {
      return {
        color: preset.color || SPECIAL_PRESET_META.fallback.color,
        text: preset.text_color || SPECIAL_PRESET_META.fallback.text,
      };
    }
    const first = this._entry?.presets?.[0];
    if (first) {
      return {
        color: first.color || SPECIAL_PRESET_META.fallback.color,
        text: first.text_color || SPECIAL_PRESET_META.fallback.text,
      };
    }
    return SPECIAL_PRESET_META.off;
  }

  _presetLabel(key, t) {
    if (key === "away") {
      const temp = this._entry?.temp_away;
      return temp !== undefined ? `${t.away} · ${temp}°C` : t.away;
    }
    if (key === "off") return t.off;
    const preset = this._entry?.presets?.find((p) => p.id === key);
    if (!preset) return key;
    return preset.temp !== undefined ? `${preset.name} · ${preset.temp}°C` : preset.name;
  }

  _updateFooterButtons() {
    const saveBtn = this.shadowRoot?.querySelector(".btn-save");
    const discardBtn = this.shadowRoot?.querySelector(".btn-discard");
    const statusEl = this.shadowRoot?.querySelector(".status-msg");
    if (saveBtn) saveBtn.disabled = !this._dirty || this._saving;
    if (discardBtn) discardBtn.disabled = !this._dirty || this._saving;
    if (statusEl) {
      statusEl.className = `status-msg ${this._feedback.kind}`.trim();
      statusEl.textContent = this._feedback.text || "";
    }
  }

  _buildHeader(t, zone) {
    const row = el("div", "header-row");
    const left = el("div", "title-group");
    const customTitle = this._config.title || `${t.title} — ${this._entry.system_name}`;
    left.appendChild(el("div", "title", customTitle));
    row.appendChild(left);

    const toggles = el("div", "toggles-row");
    toggles.appendChild(
      this._buildCheckbox(t.globalSchedule, this._entry.schedule_enabled, (checked) => {
        void this._toggleScheduleEnabled(checked, null);
      })
    );
    toggles.appendChild(
      this._buildCheckbox(t.zoneSchedule, zone.zone_schedule_enabled, (checked) => {
        void this._toggleScheduleEnabled(checked, zone.zone_id);
      })
    );
    row.appendChild(toggles);
    return row;
  }

  _buildCheckbox(labelText, checked, onChange) {
    const label = el("label", "toggle-pill");
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = Boolean(checked);
    cb.addEventListener("change", () => onChange(cb.checked));
    label.appendChild(cb);
    label.appendChild(document.createTextNode(labelText));
    return label;
  }

  _buildZoneTabs(t, activeZone) {
    const row = el("div", "tabs-row");
    const tabs = el("div", "zone-tabs");
    for (const z of this._entry.zones) {
      const btn = el(
        "button",
        `tab-btn ${z.zone_id === activeZone.zone_id ? "active" : ""}`.trim(),
        z.name
      );
      btn.type = "button";
      btn.addEventListener("click", () => this._selectZone(z.zone_id));
      tabs.appendChild(btn);
    }
    row.appendChild(tabs);

    const activeState = activeZone.hvac_mode_enabled
      ? `${this._presetLabel(activeZone.preset_mode, t)}`
      : t.hvacOff;
    row.appendChild(el("div", "live-status", `${t.currentPrefix} ${activeState}`));
    return row;
  }

  _buildPalette(t) {
    const box = el("div", "palette-box");
    box.appendChild(el("div", "palette-label", `${t.brushLabel} (${t.dayHint})`));
    const row = el("div", "palette-row");
    const keys = [
      ...(this._entry?.presets || []).map((p) => p.id),
      "away",
      "off",
    ];
    for (const key of keys) {
      const meta = this._presetMeta(key);
      const text = this._presetLabel(key, t);

      const btn = el(
        "button",
        `brush-btn ${this._activeBrush === key ? "selected" : ""}`.trim(),
        text
      );
      btn.type = "button";
      btn.style.background = meta.color;
      btn.style.color = meta.text;
      btn.addEventListener("click", () => {
        this._activeBrush = key;
        this._render();
      });
      row.appendChild(btn);
    }
    box.appendChild(row);
    return box;
  }

  _buildSlotCell(day, idx, val, t, isNow) {
    const meta = this._presetMeta(val);
    const borderCls = idx % 2 === 0 ? "hour-start" : "half-hour";
    const cell = el(
      "td",
      `slot-cell ${borderCls} ${isNow ? "now-cell" : ""}`.trim()
    );
    cell.dataset.day = day;
    cell.dataset.idx = String(idx);
    cell.style.background = meta.color;
    const dayLabel = t.days[day] || day;
    cell.title = `${dayLabel} ${formatSlotRange(idx)} · ${this._presetLabel(val, t)}`;
    cell.addEventListener("pointerdown", (ev) => {
      if (ev.pointerType === "mouse") {
        ev.preventDefault();
        this._painting = true;
      }
      this._paintCell(day, idx);
    });
    cell.addEventListener("pointerenter", (ev) => {
      if (this._painting && ev.pointerType === "mouse") {
        this._paintCell(day, idx);
      }
    });
    return cell;
  }

  _buildGrid(t, zone) {
    const wrapper = el("div", "grid-scroll");
    const table = el("table", "grid-table");
    const thead = document.createElement("thead");
    const headRow = document.createElement("tr");
    headRow.appendChild(el("th", "corner", ""));
    for (let h = 0; h < 24; h += 1) {
      const th = el("th", "", String(h).padStart(2, "0"));
      th.colSpan = 2;
      headRow.appendChild(th);
    }
    thead.appendChild(headRow);
    table.appendChild(thead);

    const tbody = document.createElement("tbody");
    const nowDay = this._entry.current_weekday;
    const nowIdx = this._entry.current_slot_index;

    for (const day of WEEKDAYS) {
      const tr = document.createElement("tr");
      const dayLabel = t.days[day] || day;
      const dayTd = el(
        "td",
        `day-cell ${day === nowDay ? "today" : ""}`.trim(),
        dayLabel
      );
      dayTd.title = `${t.fillDayPrefix} ${dayLabel}`;
      dayTd.addEventListener("click", () => this._fillDay(day));
      tr.appendChild(dayTd);

      const daySlots = this._draftWeekly[day];
      for (let idx = 0; idx < SLOTS_PER_DAY; idx += 1) {
        const isNow = day === nowDay && idx === nowIdx;
        tr.appendChild(
          this._buildSlotCell(day, idx, daySlots[idx], t, isNow)
        );
      }
      tbody.appendChild(tr);
    }
    table.appendChild(tbody);
    wrapper.appendChild(table);
    return wrapper;
  }

  _buildZoneCopySelect(t, zone) {
    const copyZoneSel = el("select", "select-input");
    copyZoneSel.appendChild(el("option", "", t.copyFromZone));
    for (const other of this._entry.zones) {
      if (other.zone_id === zone.zone_id) continue;
      const opt = el("option", "", other.name);
      opt.value = other.zone_id;
      copyZoneSel.appendChild(opt);
    }
    copyZoneSel.addEventListener("change", () => {
      if (!copyZoneSel.value) return;
      this._copyFromZone(copyZoneSel.value);
      copyZoneSel.value = "";
    });
    return copyZoneSel;
  }

  _buildSaveButtons(t, zone) {
    const saves = el("div", "save-group");
    const btnReset = el("button", "btn", t.resetBase);
    btnReset.type = "button";
    btnReset.disabled = this._saving;
    btnReset.addEventListener("click", () => {
      void this._saveSchedule(false, true);
    });
    saves.appendChild(btnReset);

    if (this._entry.zones.length > 1) {
      const btnApplyAllZones = el("button", "btn", t.applyAllZones);
      btnApplyAllZones.type = "button";
      btnApplyAllZones.disabled = this._saving;
      btnApplyAllZones.addEventListener("click", () => {
        void this._saveSchedule(true, false);
      });
      saves.appendChild(btnApplyAllZones);
    }

    const btnDiscard = el("button", "btn btn-discard", t.discard);
    btnDiscard.type = "button";
    btnDiscard.disabled = !this._dirty || this._saving;
    btnDiscard.addEventListener("click", () => {
      this._dirty = false;
      this._feedback = { kind: "", text: "" };
      const firstPresetId = this._entry?.presets?.[0]?.id || "preset_1";
      this._draftWeekly = cloneWeekly(zone.weekly_schedule, firstPresetId);
      this._render();
    });
    saves.appendChild(btnDiscard);

    const btnSave = el("button", "btn primary btn-save", t.save);
    btnSave.type = "button";
    btnSave.disabled = !this._dirty || this._saving;
    btnSave.addEventListener("click", () => {
      void this._saveSchedule(false, false);
    });
    saves.appendChild(btnSave);
    return saves;
  }

  _buildToolbar(t, zone) {
    const row = el("div", "toolbar-row");
    const tools = el("div", "tools-group");

    tools.appendChild(el("span", "live-status", t.sourceDay));
    const daySel = el("select", "select-input");
    for (const d of WEEKDAYS) {
      const opt = el("option", "", t.days[d] || d);
      opt.value = d;
      opt.selected = d === this._sourceDay;
      daySel.appendChild(opt);
    }
    daySel.addEventListener("change", () => {
      this._sourceDay = daySel.value;
    });
    tools.appendChild(daySel);

    const btnWeekdays = el("button", "btn", t.applyWeekdays);
    btnWeekdays.type = "button";
    btnWeekdays.addEventListener("click", () =>
      this._copyDayToTargets(["mon", "tue", "wed", "thu", "fri"])
    );
    tools.appendChild(btnWeekdays);

    const btnWeekend = el("button", "btn", t.applyWeekend);
    btnWeekend.type = "button";
    btnWeekend.addEventListener("click", () =>
      this._copyDayToTargets(["sat", "sun"])
    );
    tools.appendChild(btnWeekend);

    const btnAllDays = el("button", "btn", t.applyAllDays);
    btnAllDays.type = "button";
    btnAllDays.addEventListener("click", () => this._copyDayToTargets(WEEKDAYS));
    tools.appendChild(btnAllDays);

    if (this._entry.zones.length > 1) {
      tools.appendChild(this._buildZoneCopySelect(t, zone));
    }

    row.appendChild(tools);
    row.appendChild(this._buildSaveButtons(t, zone));
    return row;
  }

  _render() {
    if (!this.shadowRoot) return;
    const t = getLangStrings(this._hass);
    this.shadowRoot.replaceChildren();
    this.shadowRoot.appendChild(el("style", "", EDITOR_STYLES));

    const card = el("div", "card");
    if (!this._entry) {
      card.appendChild(
        el("div", "", this._hass ? t.empty : t.loading)
      );
      this.shadowRoot.appendChild(card);
      return;
    }

    const zone = this._getActiveZone();
    if (!zone || !this._draftWeekly) {
      card.appendChild(el("div", "", t.empty));
      this.shadowRoot.appendChild(card);
      return;
    }

    card.appendChild(this._buildHeader(t, zone));
    card.appendChild(this._buildZoneTabs(t, zone));
    card.appendChild(this._buildPalette(t));
    card.appendChild(this._buildGrid(t, zone));
    card.appendChild(this._buildToolbar(t, zone));

    const status = el(
      "div",
      `status-msg ${this._feedback.kind}`.trim(),
      this._feedback.text || ""
    );
    card.appendChild(status);
    this.shadowRoot.appendChild(card);
  }
}

const OVERVIEW_STYLES = `
:host {
  display: block;
  font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif);
  color: var(--primary-text-color);
}
.ov-stack {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.card {
  background: var(--ha-card-background, var(--card-background-color, #fff));
  border-radius: var(--ha-card-border-radius, 12px);
  border: 1px solid var(--ha-card-border-color, var(--divider-color, #e2e8f0));
  box-shadow: var(--ha-card-box-shadow, none);
  padding: 16px;
}
.sys-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}
.sys-title-wrap {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
.sys-title {
  font-size: 1.15rem;
  font-weight: 600;
}
.phase-pill {
  font-size: 0.78rem;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid transparent;
}
.phase-pill.off {
  background: rgba(100, 116, 139, 0.14);
  color: var(--secondary-text-color);
}
.phase-pill.active {
  background: rgba(245, 158, 11, 0.18);
  color: #b45309;
  border-color: rgba(245, 158, 11, 0.45);
}
.phase-pill.cooldown {
  background: rgba(14, 165, 233, 0.16);
  color: #0369a1;
  border-color: rgba(14, 165, 233, 0.4);
}
.phase-pill.manual {
  background: rgba(99, 102, 241, 0.16);
  color: #4338ca;
  border-color: rgba(99, 102, 241, 0.4);
}
.phase-pill.problem {
  background: rgba(220, 38, 38, 0.15);
  color: var(--error-color, #dc2626);
  border-color: rgba(220, 38, 38, 0.45);
}
.telemetry-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.chip {
  font-size: 0.78rem;
  padding: 4px 9px;
  border-radius: 8px;
  background: var(--secondary-background-color, rgba(127, 127, 127, 0.12));
  color: var(--primary-text-color);
  font-weight: 500;
}
.chip.hot {
  background: rgba(239, 68, 68, 0.16);
  color: #b91c1c;
}
.problem-alert {
  margin-top: 10px;
  padding: 9px 12px;
  border-radius: 8px;
  background: rgba(220, 38, 38, 0.11);
  border: 1px solid rgba(220, 38, 38, 0.35);
  color: var(--error-color, #dc2626);
  font-size: 0.85rem;
  font-weight: 500;
}
.switch-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}
.sw-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 12px;
  border-radius: 999px;
  border: 1px solid var(--divider-color, #cbd5e1);
  background: var(--secondary-background-color, rgba(127, 127, 127, 0.1));
  color: var(--primary-text-color);
  font-size: 0.84rem;
  font-weight: 500;
  cursor: pointer;
}
.sw-btn.on {
  background: var(--primary-color, #03a9f4);
  color: var(--text-primary-color, #fff);
  border-color: var(--primary-color, #03a9f4);
}
.sw-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.zones-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(310px, 1fr));
  gap: 14px;
}
.zone-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 8px;
  margin-bottom: 10px;
}
.zone-name {
  font-size: 1.05rem;
  font-weight: 600;
}
.badges-wrap {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 4px;
}
.z-badge {
  font-size: 0.74rem;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--secondary-background-color, rgba(127, 127, 127, 0.14));
  color: var(--secondary-text-color);
}
.z-badge.heat {
  background: rgba(239, 68, 68, 0.16);
  color: #dc2626;
}
.z-badge.cool {
  background: rgba(14, 165, 233, 0.16);
  color: #0284c7;
}
.z-badge.valve-open {
  background: rgba(22, 163, 74, 0.16);
  color: #15803d;
}
.hvac-btn {
  padding: 5px 11px;
  border-radius: 8px;
  border: 1px solid var(--divider-color, #cbd5e1);
  background: var(--secondary-background-color, rgba(127, 127, 127, 0.1));
  color: var(--primary-text-color);
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
}
.hvac-btn.heat {
  background: rgba(245, 158, 11, 0.18);
  border-color: rgba(245, 158, 11, 0.55);
  color: #b45309;
}
.temp-box {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--secondary-background-color, rgba(127, 127, 127, 0.08));
  margin-bottom: 10px;
}
.temp-readout {
  display: flex;
  gap: 16px;
  align-items: baseline;
}
.temp-label {
  font-size: 0.72rem;
  color: var(--secondary-text-color);
  display: block;
}
.temp-val {
  font-size: 1.25rem;
  font-weight: 600;
}
.step-btns {
  display: flex;
  gap: 6px;
}
.step-btn {
  width: 34px;
  height: 32px;
  border-radius: 8px;
  border: 1px solid var(--divider-color, #cbd5e1);
  background: var(--card-background-color, #fff);
  color: var(--primary-text-color);
  font-size: 1rem;
  font-weight: 600;
  cursor: pointer;
}
.presets-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 12px;
}
.preset-pill {
  padding: 4px 9px;
  border-radius: 999px;
  border: 1px solid var(--divider-color, #cbd5e1);
  background: transparent;
  color: var(--primary-text-color);
  font-size: 0.76rem;
  cursor: pointer;
}
.preset-pill.active {
  background: var(--primary-color, #03a9f4);
  border-color: var(--primary-color, #03a9f4);
  color: var(--text-primary-color, #fff);
  font-weight: 600;
}
.preset-pill.override {
  border-style: dashed;
  border-color: #d97706;
  color: #d97706;
  cursor: default;
}
.zone-foot {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  padding-top: 8px;
  border-top: 1px solid var(--divider-color, #e2e8f0);
  font-size: 0.78rem;
  color: var(--secondary-text-color);
}
.foot-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}
.win-warn {
  color: #b45309;
  font-weight: 600;
}
.link-btn {
  padding: 4px 9px;
  border-radius: 8px;
  border: 1px solid var(--divider-color, #cbd5e1);
  background: transparent;
  color: var(--primary-color, #03a9f4);
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
}
.err-line {
  font-size: 0.82rem;
  color: var(--error-color, #dc2626);
  margin-top: 6px;
}
`;

function resolvePhaseClass(entry) {
  if (entry.problem_detected) return "problem";
  if (entry.generator_phase === "stopping_cooldown" || entry.in_cooldown) {
    return "cooldown";
  }
  if (entry.generator_phase === "manual_override") return "manual";
  if (entry.generator_phase === "running" || entry.generator_phase === "starting") {
    return "active";
  }
  return "off";
}

function resolveZoneStatusBadge(zone, t) {
  if (zone.requesting_heat) {
    return { cls: "z-badge heat", text: t.heatingBadge };
  }
  if (zone.forced_open_reason?.includes("smaltimento")) {
    return { cls: "z-badge cool", text: t.cooldownBadge };
  }
  if (zone.forced_open_reason?.includes("manuale")) {
    return { cls: "z-badge heat", text: t.manualSafetyBadge };
  }
  if (!zone.hvac_mode_enabled) return { cls: "z-badge", text: t.offBadge };
  if (zone.lookahead_inhibited) {
    return { cls: "z-badge cool", text: t.lookaheadBadge };
  }
  return { cls: "z-badge", text: t.idleBadge };
}

function resolveWindowText(zone, t) {
  if (!zone.window_enabled || !zone.window_sensors_count) return "";
  if (zone.open_window_count <= 0) return t.winClosed;
  if (zone.window_timer_minutes_left > 0) {
    return `${t.winOpenCountdown} (~${zone.window_timer_minutes_left}m)`;
  }
  return t.winOpenPaused;
}

function resolveCooldownChipLabel(t, entry) {
  if (!entry.in_cooldown) return "";
  if (entry.cooldown_remaining_minutes > 0) {
    return `${t.cooldownRemaining} ${entry.cooldown_remaining_minutes}m`;
  }
  if (entry.cooldown_waiting_for_watt) {
    return t.cooldownWaitingWatt;
  }
  return "";
}

class SzhOverviewView extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._entry = null;
    this._busy = false;
    this._error = "";
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  set entry(entry) {
    this._entry = entry;
    this._render();
  }

  async _callService(domain, service, data) {
    if (!this._hass || this._busy) return;
    this._busy = true;
    this._error = "";
    this._render();
    try {
      await this._hass.callService(domain, service, data);
      this.dispatchEvent(new CustomEvent("szh-refresh", { bubbles: true, composed: true }));
    } catch (err) {
      this._error = formatErrorMessage(err, getLangStrings(this._hass).actionErr);
    } finally {
      this._busy = false;
      this._render();
    }
  }

  _buildSystemTelemetry(t, entry) {
    const telemetry = el("div", "telemetry-row");
    const heaterClass = entry.heater_on ? "chip hot" : "chip";
    const heaterLabel = entry.heater_on ? t.generatorOn : t.generatorOff;
    telemetry.appendChild(el("span", heaterClass, heaterLabel));
    if (entry.use_power_sensor && entry.current_power_watt !== null) {
      telemetry.appendChild(el("span", "chip", `${Math.round(entry.current_power_watt)} W`));
    }
    const cooldownChip = resolveCooldownChipLabel(t, entry);
    if (cooldownChip) {
      telemetry.appendChild(el("span", "chip", cooldownChip));
    }
    if (entry.lookahead_enabled) {
      telemetry.appendChild(el("span", "chip", t.lookaheadChip));
    }
    return telemetry;
  }

  _buildSystemSwitches(t, entry) {
    const switches = el("div", "switch-row");
    const ids = entry.entity_ids || {};
    const switchDefs = [
      { label: t.masterToggle, active: entry.master_enabled, eid: ids.master_switch },
      { label: t.awayToggle, active: entry.global_away_mode, eid: ids.away_switch },
      { label: t.scheduleToggle, active: entry.schedule_enabled, eid: ids.schedule_switch },
    ];
    for (const sw of switchDefs) {
      if (!sw.eid) continue;
      const btnClass = sw.active ? "sw-btn on" : "sw-btn";
      const btn = el("button", btnClass, sw.label);
      btn.type = "button";
      btn.disabled = this._busy;
      const service = sw.active ? "turn_off" : "turn_on";
      btn.addEventListener("click", () => {
        void this._callService("switch", service, { entity_id: sw.eid });
      });
      switches.appendChild(btn);
    }
    return switches;
  }

  _buildSystemBanner(t, entry) {
    const card = el("div", "card");
    const top = el("div", "sys-top");

    const titleWrap = el("div", "sys-title-wrap");
    titleWrap.appendChild(el("div", "sys-title", entry.system_name || "Smart Zone Heating"));
    titleWrap.appendChild(
      el("span", `phase-pill ${resolvePhaseClass(entry)}`, entry.system_state || "")
    );
    top.appendChild(titleWrap);
    top.appendChild(this._buildSystemTelemetry(t, entry));
    card.appendChild(top);

    if (entry.problem_detected && entry.unavailable_labels?.length) {
      card.appendChild(
        el(
          "div",
          "problem-alert",
          `${t.problemBanner} ${entry.unavailable_labels.join(", ")}`
        )
      );
    }

    card.appendChild(this._buildSystemSwitches(t, entry));

    if (this._error) {
      card.appendChild(el("div", "err-line", this._error));
    }
    return card;
  }

  _buildZoneCard(t, entry, zone) {
    const card = el("div", "card");
    const head = el("div", "zone-head");
    const left = el("div");
    left.appendChild(el("div", "zone-name", zone.name));

    const badges = el("div", "badges-wrap");
    const statusBadge = resolveZoneStatusBadge(zone, t);
    badges.appendChild(el("span", statusBadge.cls, statusBadge.text));
    badges.appendChild(
      el(
        "span",
        `z-badge ${zone.valve_on ? "valve-open" : ""}`.trim(),
        zone.valve_on ? t.valveOpen : t.valveClosed
      )
    );
    left.appendChild(badges);
    head.appendChild(left);

    if (zone.climate_entity_id) {
      const nextMode = zone.hvac_mode_enabled ? "off" : "heat";
      const hvacBtn = el(
        "button",
        `hvac-btn ${zone.hvac_mode_enabled ? "heat" : ""}`.trim(),
        zone.hvac_mode_enabled ? t.hvacHeat : t.hvacOff
      );
      hvacBtn.type = "button";
      hvacBtn.disabled = this._busy;
      hvacBtn.addEventListener("click", () => {
        void this._callService("climate", "set_hvac_mode", {
          entity_id: zone.climate_entity_id,
          hvac_mode: nextMode,
        });
      });
      head.appendChild(hvacBtn);
    }
    card.appendChild(head);

    card.appendChild(this._buildZoneTempBox(t, zone));
    card.appendChild(this._buildZonePresets(t, entry, zone));
    card.appendChild(this._buildZoneFooter(t, zone));
    return card;
  }

  _buildZoneTempBox(t, zone) {
    const box = el("div", "temp-box");
    const readout = el("div", "temp-readout");

    const currWrap = el("div");
    currWrap.appendChild(el("span", "temp-label", t.currentTemp));
    currWrap.appendChild(el("span", "temp-val", formatTempC(zone.current_temp)));
    readout.appendChild(currWrap);

    const targWrap = el("div");
    targWrap.appendChild(el("span", "temp-label", t.targetTemp));
    targWrap.appendChild(el("span", "temp-val", formatTempC(zone.target_temp)));
    readout.appendChild(targWrap);
    box.appendChild(readout);

    if (zone.climate_entity_id) {
      const steps = el("div", "step-btns");
      for (const delta of [-0.5, 0.5]) {
        const btn = el("button", "step-btn", delta < 0 ? "−" : "+");
        btn.type = "button";
        btn.disabled = this._busy;
        btn.addEventListener("click", () => {
          const base = Number(zone.target_temp ?? 20.0);
          const next = Math.min(30.0, Math.max(5.0, Math.round((base + delta) * 2) / 2));
          void this._callService("climate", "set_temperature", {
            entity_id: zone.climate_entity_id,
            temperature: next,
          });
        });
        steps.appendChild(btn);
      }
      box.appendChild(steps);
    }
    return box;
  }

  _buildZonePresets(t, entry, zone) {
    const row = el("div", "presets-row");
    if (zone.preset_mode === "none") {
      const ovrMins = Number(zone.manual_override_remaining_minutes || 0);
      const ovrLabel = ovrMins > 0 ? `${t.manualOverride} (~${ovrMins}m)` : t.manualOverride;
      row.appendChild(el("span", "preset-pill override", ovrLabel));
    }
    for (const preset of entry.presets || []) {
      const label = preset.temp !== undefined ? `${preset.name} · ${preset.temp}°` : preset.name;
      const btn = el(
        "button",
        `preset-pill ${zone.preset_mode === preset.id ? "active" : ""}`.trim(),
        label
      );
      btn.type = "button";
      btn.disabled = this._busy || !zone.climate_entity_id;
      btn.addEventListener("click", () => {
        void this._callService("climate", "set_preset_mode", {
          entity_id: zone.climate_entity_id,
          preset_mode: preset.name,
        });
      });
      row.appendChild(btn);
    }
    const awayTemp = entry.temp_away;
    const awayLabel = awayTemp !== undefined ? `${t.away} · ${awayTemp}°` : t.away;
    const awayBtn = el(
      "button",
      `preset-pill ${zone.preset_mode === "away" ? "active" : ""}`.trim(),
      awayLabel
    );
    awayBtn.type = "button";
    awayBtn.disabled = this._busy || !zone.climate_entity_id;
    awayBtn.addEventListener("click", () => {
      void this._callService("climate", "set_preset_mode", {
        entity_id: zone.climate_entity_id,
        preset_mode: "away",
      });
    });
    row.appendChild(awayBtn);
    return row;
  }

  _buildZoneFooter(t, zone) {
    const foot = el("div", "zone-foot");
    const tags = el("div", "foot-tags");
    const winText = resolveWindowText(zone, t);
    if (winText) {
      const cls = zone.open_window_count > 0 ? "win-warn" : "";
      tags.appendChild(el("span", cls, winText));
    }
    let schedText = t.scheduleActive;
    if (!zone.zone_schedule_enabled) {
      schedText = t.scheduleDisabled;
    } else if (zone.schedule_paused_hvac) {
      schedText = t.schedulePaused;
    }
    tags.appendChild(el("span", "", schedText));
    foot.appendChild(tags);

    const editBtn = el("button", "link-btn", t.editScheduleBtn);
    editBtn.type = "button";
    editBtn.addEventListener("click", () => {
      this.dispatchEvent(
        new CustomEvent("szh-open-schedule", {
          detail: { zoneId: zone.zone_id },
          bubbles: true,
          composed: true,
        })
      );
    });
    foot.appendChild(editBtn);
    return foot;
  }

  _render() {
    if (!this.shadowRoot) return;
    const t = getLangStrings(this._hass);
    this.shadowRoot.replaceChildren(el("style", "", OVERVIEW_STYLES));

    if (!this._entry) {
      this.shadowRoot.appendChild(el("div", "card", t.loading));
      return;
    }
    if (!this._entry.zones?.length) {
      this.shadowRoot.appendChild(el("div", "card", t.empty));
      return;
    }

    const stack = el("div", "ov-stack");
    stack.appendChild(this._buildSystemBanner(t, this._entry));
    const grid = el("div", "zones-grid");
    for (const zone of this._entry.zones) {
      grid.appendChild(this._buildZoneCard(t, this._entry, zone));
    }
    stack.appendChild(grid);
    this.shadowRoot.appendChild(stack);
  }
}

class SzhScheduleCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._entry = null;
    this._lastSig = "";
    this._fetching = false;
    this._viewEl = null;
  }

  setConfig(config) {
    this._config = config || {};
    this._ensureView();
    if (this._config.view !== "overview" && this._viewEl?.setConfig) {
      this._viewEl.setConfig(this._config);
    }
  }

  _ensureView() {
    if (!this.shadowRoot) return;
    const wantTag = this._config.view === "overview" ? OVERVIEW_TAG : EDITOR_TAG;
    if (this._viewEl?.tagName.toLowerCase() === wantTag) return;
    this._viewEl = document.createElement(wantTag);
    this.shadowRoot.replaceChildren(this._viewEl);
  }

  set hass(hass) {
    const first = !this._hass && Boolean(hass);
    this._hass = hass;
    this._ensureView();
    if (!this._viewEl) return;
    if (this._config.view !== "overview") {
      this._viewEl.hass = hass;
      return;
    }
    this._viewEl.hass = hass;
    const sig = computeTrackedSignature(hass, this._entry);
    if (first || sig !== this._lastSig) {
      this._lastSig = sig;
      void this._fetchOverview();
    }
  }

  async _fetchOverview() {
    if (!this._hass || this._fetching) return;
    this._fetching = true;
    try {
      const msg = { type: "smart_zone_heating/get_schedule" };
      if (this._config.entry_id) msg.entry_id = this._config.entry_id;
      const resp = await this._hass.connection.sendMessagePromise(msg);
      this._entry = resp?.entries?.[0] || null;
      if (this._viewEl && this._config.view === "overview") {
        this._viewEl.entry = this._entry;
      }
    } catch (err) {
      console.warn("[SZH] Overview fetch failed:", err);
      if (this._viewEl && this._config.view === "overview") {
        this._viewEl.entry = null;
      }
    } finally {
      this._fetching = false;
    }
  }

  getCardSize() {
    return 7;
  }

  static getStubConfig() {
    return {};
  }
}

const PANEL_STYLES = `
:host {
  display: block;
  min-height: 100vh;
  background: var(--primary-background-color, #f1f5f9);
}
.topbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 56px;
  padding: 6px 16px;
  background: var(--app-header-background-color, var(--primary-color));
  color: var(--app-header-text-color, #fff);
}
.topbar-left {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 1.12rem;
  font-weight: 500;
}
.topbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
}
.panel-tabs {
  display: inline-flex;
  background: rgba(0, 0, 0, 0.16);
  border-radius: 999px;
  padding: 3px;
  gap: 4px;
}
.panel-tab {
  border: none;
  background: transparent;
  color: inherit;
  padding: 6px 14px;
  border-radius: 999px;
  cursor: pointer;
  font-size: 0.86rem;
  font-weight: 500;
  opacity: 0.86;
}
.panel-tab.active {
  background: rgba(255, 255, 255, 0.94);
  color: #0f172a;
  font-weight: 600;
  opacity: 1;
}
.entry-select {
  padding: 5px 10px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.35);
  background: rgba(0, 0, 0, 0.18);
  color: inherit;
  font-size: 0.84rem;
}
.content {
  max-width: 1280px;
  margin: 16px auto;
  padding: 0 16px 24px;
}
`;

class SzhSchedulePanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._narrow = false;
    this._rendered = false;
    this._activeTab = "overview";
    this._entries = [];
    this._selectedEntryId = null;
    this._selectedZoneId = null;
    this._fetching = false;
    this._lastSig = "";
    this._overview = null;
    this._editor = null;
    this._menuBtn = null;
    this._titleEl = null;
    this._tabOverviewBtn = null;
    this._tabScheduleBtn = null;
    this._entrySelect = null;
  }

  set hass(hass) {
    const first = !this._hass && Boolean(hass);
    this._hass = hass;
    this._ensureRendered();
    if (this._menuBtn) {
      this._menuBtn.hass = hass;
      this._menuBtn.narrow = this._narrow;
    }
    this._syncHeaderLabels();
    if (this._overview) this._overview.hass = hass;
    if (this._editor) this._editor.hass = hass;

    const currentEntry = this._getCurrentEntry();
    const sig = computeTrackedSignature(hass, currentEntry);
    if (first || sig !== this._lastSig) {
      this._lastSig = sig;
      void this._fetchEntries();
    }
  }

  set narrow(narrow) {
    this._narrow = Boolean(narrow);
    if (this._menuBtn) this._menuBtn.narrow = this._narrow;
  }

  _getCurrentEntry() {
    if (!this._entries.length) return null;
    return (
      this._entries.find((e) => e.entry_id === this._selectedEntryId) ||
      this._entries[0]
    );
  }

  async _fetchEntries() {
    if (!this._hass || this._fetching) return;
    this._fetching = true;
    try {
      const resp = await this._hass.connection.sendMessagePromise({
        type: "smart_zone_heating/get_schedule",
      });
      this._entries = resp?.entries || [];
      if (
        this._entries.length &&
        !this._entries.some((e) => e.entry_id === this._selectedEntryId)
      ) {
        this._selectedEntryId = this._entries[0].entry_id;
      }
      this._syncViews();
    } catch (err) {
      console.warn("[SZH] Panel entries fetch failed:", err);
      if (this._overview) this._overview.entry = null;
    } finally {
      this._fetching = false;
    }
  }

  _switchTab(tab, zoneId = null) {
    this._activeTab = tab;
    if (zoneId) this._selectedZoneId = zoneId;
    this._syncViews();
  }

  _syncHeaderLabels() {
    const t = getLangStrings(this._hass);
    if (this._titleEl) {
      const sub = this._activeTab === "overview" ? t.tabOverview : t.tabSchedule;
      this._titleEl.textContent = `Smart Zone Heating — ${sub}`;
    }
    if (this._tabOverviewBtn) {
      this._tabOverviewBtn.textContent = t.tabOverview;
      this._tabOverviewBtn.className = `panel-tab ${this._activeTab === "overview" ? "active" : ""}`.trim();
    }
    if (this._tabScheduleBtn) {
      this._tabScheduleBtn.textContent = t.tabSchedule;
      this._tabScheduleBtn.className = `panel-tab ${this._activeTab === "schedule" ? "active" : ""}`.trim();
    }
  }

  _syncViews() {
    this._syncHeaderLabels();
    const entry = this._getCurrentEntry();
    if (this._entrySelect) {
      this._entrySelect.style.display = this._entries.length > 1 ? "" : "none";
      const opts = this._entries.map((e) => {
        const opt = el("option", "", e.system_name || e.entry_id);
        opt.value = e.entry_id;
        opt.selected = e.entry_id === entry?.entry_id;
        return opt;
      });
      this._entrySelect.replaceChildren(...opts);
    }
    if (!this._overview || !this._editor) return;
    this._overview.style.display = this._activeTab === "overview" ? "block" : "none";
    this._editor.style.display = this._activeTab === "schedule" ? "block" : "none";
    this._overview.entry = entry;
    if (entry) {
      const cfg = { entry_id: entry.entry_id };
      if (this._selectedZoneId) cfg.zone_id = this._selectedZoneId;
      this._editor.setConfig(cfg);
      if (this._hass) this._editor.hass = this._hass;
    }
  }

  _ensureRendered() {
    if (this._rendered || !this.shadowRoot) return;
    this._rendered = true;
    this.shadowRoot.appendChild(el("style", "", PANEL_STYLES));

    const topbar = el("div", "topbar");
    const left = el("div", "topbar-left");
    const menuBtn = document.createElement("ha-menu-button");
    menuBtn.hass = this._hass;
    menuBtn.narrow = this._narrow;
    this._menuBtn = menuBtn;
    left.appendChild(menuBtn);

    this._titleEl = el("div", "", "Smart Zone Heating");
    left.appendChild(this._titleEl);
    topbar.appendChild(left);

    const right = el("div", "topbar-right");
    const sel = el("select", "entry-select");
    sel.style.display = "none";
    sel.addEventListener("change", () => {
      this._selectedEntryId = sel.value;
      this._selectedZoneId = null;
      this._syncViews();
    });
    this._entrySelect = sel;
    right.appendChild(sel);

    const tabs = el("div", "panel-tabs");
    this._tabOverviewBtn = el("button", "panel-tab active", "Overview");
    this._tabOverviewBtn.type = "button";
    this._tabOverviewBtn.addEventListener("click", () => this._switchTab("overview"));
    this._tabScheduleBtn = el("button", "panel-tab", "Schedule");
    this._tabScheduleBtn.type = "button";
    this._tabScheduleBtn.addEventListener("click", () => this._switchTab("schedule"));
    tabs.appendChild(this._tabOverviewBtn);
    tabs.appendChild(this._tabScheduleBtn);
    right.appendChild(tabs);

    topbar.appendChild(right);
    this.shadowRoot.appendChild(topbar);

    const content = el("div", "content");
    this._overview = document.createElement(OVERVIEW_TAG);
    this._overview.addEventListener("szh-open-schedule", (ev) => {
      this._switchTab("schedule", ev.detail?.zoneId || null);
    });
    this._overview.addEventListener("szh-refresh", () => {
      void this._fetchEntries();
    });
    content.appendChild(this._overview);

    this._editor = document.createElement(EDITOR_TAG);
    this._editor.setConfig({});
    this._editor.style.display = "none";
    this._editor.addEventListener("szh-refresh", () => {
      void this._fetchEntries();
    });
    content.appendChild(this._editor);

    this.shadowRoot.appendChild(content);
    this._syncViews();
  }
}

if (!customElements.get(OVERVIEW_TAG)) {
  customElements.define(OVERVIEW_TAG, SzhOverviewView);
}
if (!customElements.get(EDITOR_TAG)) {
  customElements.define(EDITOR_TAG, SzhScheduleEditor);
}
if (!customElements.get(CARD_TAG)) {
  customElements.define(CARD_TAG, SzhScheduleCard);
}
if (!customElements.get(PANEL_TAG)) {
  customElements.define(PANEL_TAG, SzhSchedulePanel);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === CARD_TAG)) {
  window.customCards.push({
    type: CARD_TAG,
    name: "Smart Zone Heating: Weekly Schedule",
    description:
      "Interactive 7-day x 30-min heating schedule matrix for Smart Zone Heating zones.",
    preview: false,
  });
}
