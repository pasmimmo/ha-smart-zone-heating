const CARD_TAG = "szh-schedule-card";
const PANEL_TAG = "szh-schedule-panel";
const EDITOR_TAG = "szh-schedule-editor";
const WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const SLOTS_PER_DAY = 48;

const PRESET_META = {
  slot_1: { color: "#f59e0b", text: "#111827" },
  slot_2: { color: "#0ea5e9", text: "#ffffff" },
  slot_3: { color: "#ef4444", text: "#ffffff" },
  slot_4: { color: "#6366f1", text: "#ffffff" },
  away: { color: "#10b981", text: "#ffffff" },
  off: { color: "#64748b", text: "#ffffff" },
};

const I18N = {
  it: {
    title: "Programmazione Settimanale",
    loading: "Caricamento programmazione...",
    empty: "Nessuna istanza Smart Zone Heating configurata.",
    days: {
      mon: "Lun",
      tue: "Mar",
      wed: "Mer",
      thu: "Gio",
      fri: "Ven",
      sat: "Sab",
      sun: "Dom",
    },
    away: "Fuori Casa",
    off: "Spento",
    disabledSuffix: "(disabilitata)",
    globalSchedule: "Programmazione oraria globale",
    zoneSchedule: "Attiva su questo piano",
    brushLabel: "Seleziona fascia da applicare (click o trascina col mouse):",
    dayHint: "Clicca un giorno per riempirlo",
    fillDayPrefix: "Riempi tutto",
    sourceDay: "Copia da:",
    applyWeekdays: "Applica a Feriali (Lun-Ven)",
    applyWeekend: "Applica a Weekend (Sab-Dom)",
    applyAllDays: "Tutti i giorni",
    copyFromZone: "Copia da altro piano...",
    applyAllZones: "Applica a tutti i piani",
    resetBase: "Ripristina da fasce base",
    save: "Salva",
    discard: "Annulla",
    unsaved: "Modifiche non salvate",
    savedOk: "Programmazione settimanale salvata.",
    resetOk: "Ripristinata programmazione dalle 4 fasce orarie base.",
    saveErr: "Errore nel salvataggio della programmazione.",
    customBadge: "Settimanale personalizzata",
    baseBadge: "Derivata da 4 fasce base",
    currentPrefix: "Attuale:",
    hvacOff: "OFF",
    disabledTag: "Pausa",
  },
  en: {
    title: "Weekly Schedule",
    loading: "Loading schedule...",
    empty: "No Smart Zone Heating instance found.",
    days: {
      mon: "Mon",
      tue: "Tue",
      wed: "Wed",
      thu: "Thu",
      fri: "Fri",
      sat: "Sat",
      sun: "Sun",
    },
    away: "Away",
    off: "Off",
    disabledSuffix: "(disabled)",
    globalSchedule: "Global schedule",
    zoneSchedule: "Active for this floor",
    brushLabel: "Select preset brush (click or mouse-drag cells):",
    dayHint: "Click day name to fill entire day",
    fillDayPrefix: "Fill",
    sourceDay: "Copy from:",
    applyWeekdays: "Apply to Weekdays (Mon-Fri)",
    applyWeekend: "Apply to Weekend (Sat-Sun)",
    applyAllDays: "All 7 days",
    copyFromZone: "Copy from floor...",
    applyAllZones: "Apply to all floors",
    resetBase: "Reset to 4 base slots",
    save: "Save",
    discard: "Discard",
    unsaved: "Unsaved changes",
    savedOk: "Weekly schedule saved.",
    resetOk: "Reset schedule from the 4 base time slots.",
    saveErr: "Failed to save schedule.",
    customBadge: "Custom weekly grid",
    baseBadge: "Derived from 4 base slots",
    currentPrefix: "Now:",
    hvacOff: "OFF",
    disabledTag: "Paused",
  },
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

function cloneWeekly(weekly) {
  const out = {};
  for (const day of WEEKDAYS) {
    out[day] = Array.isArray(weekly?.[day])
      ? [...weekly[day]]
      : new Array(SLOTS_PER_DAY).fill("slot_1");
  }
  return out;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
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
.brush-btn.disabled-slot {
  opacity: 0.55;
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
    this._activeBrush = "slot_1";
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
    this._config = config || {};
    if (this._config.zone_id) {
      this._selectedZoneId = this._config.zone_id;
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
    const states = hass?.states;
    if (!states) return "";
    const parts = [];
    for (const [eid, st] of Object.entries(states)) {
      const attrs = st?.attributes || {};
      const isZoneClimate =
        eid.startsWith("climate.") && attrs.active_slot_key !== undefined;
      const isScheduleSwitch =
        eid.includes("programmazione_oraria") || eid.includes("schedule_enabled");
      if (isZoneClimate || isScheduleSwitch) {
        parts.push(`${eid}:${st.last_updated}`);
      }
    }
    return parts.toSorted((a, b) => a.localeCompare(b)).join("|");
  }

  _setRequestError(err, fallbackText) {
    const detail = err?.message ? ` (${err.message})` : "";
    this._feedback = { kind: "err", text: `${fallbackText}${detail}` };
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
        const validZone = this._entry.zones.some(
          (z) => z.zone_id === this._selectedZoneId
        );
        if (!validZone) {
          this._selectedZoneId = this._entry.zones[0].zone_id;
        }
        if (!this._dirty) {
          const activeZone = this._getActiveZone();
          this._draftWeekly = activeZone
            ? cloneWeekly(activeZone.weekly_schedule)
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
    this._draftWeekly = zone ? cloneWeekly(zone.weekly_schedule) : null;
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
      const meta = PRESET_META[this._activeBrush] || PRESET_META.slot_1;
      cell.style.background = meta.color;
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
    this._draftWeekly = cloneWeekly(src.weekly_schedule);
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
      this._draftWeekly = zone ? cloneWeekly(zone.weekly_schedule) : null;
      this._dirty = false;
      this._feedback = { kind: "ok", text: resetBase ? t.resetOk : t.savedOk };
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
    } catch (err) {
      this._setRequestError(err, getLangStrings(this._hass).saveErr);
    } finally {
      this._render();
    }
  }

  _presetLabel(zone, key, t) {
    if (key === "away") {
      const temp = zone?.slot_temps?.away;
      return temp !== undefined ? `${t.away} (${temp}°C)` : t.away;
    }
    if (key === "off") return t.off;
    const slotInfo = this._entry?.slots?.find((s) => s.key === key);
    const name = slotInfo?.name || key;
    const temp = zone?.slot_temps?.[key];
    return temp !== undefined ? `${name} · ${temp}°C` : name;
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

    const badge = el(
      "span",
      `badge ${zone.has_custom_weekly ? "custom" : ""}`.trim(),
      zone.has_custom_weekly ? t.customBadge : t.baseBadge
    );
    left.appendChild(badge);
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
      ? `${this._presetLabel(activeZone, activeZone.preset_mode, t)}`
      : t.hvacOff;
    row.appendChild(el("div", "live-status", `${t.currentPrefix} ${activeState}`));
    return row;
  }

  _buildPalette(t, zone) {
    const box = el("div", "palette-box");
    box.appendChild(el("div", "palette-label", `${t.brushLabel} (${t.dayHint})`));
    const row = el("div", "palette-row");
    const keys = ["slot_1", "slot_2", "slot_3", "slot_4", "away", "off"];
    for (const key of keys) {
      const meta = PRESET_META[key];
      const slotGlobal = this._entry.slots.find((s) => s.key === key);
      const isDisabled =
        slotGlobal && (!slotGlobal.enabled || !zone.slots_enabled?.[key]);
      let text = this._presetLabel(zone, key, t);
      if (isDisabled) text = `${text} ${t.disabledSuffix}`;

      const btn = el(
        "button",
        `brush-btn ${this._activeBrush === key ? "selected" : ""} ${isDisabled ? "disabled-slot" : ""}`.trim(),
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

  _buildSlotCell(day, idx, val, zone, t, isNow) {
    const meta = PRESET_META[val] || PRESET_META.slot_1;
    const borderCls = idx % 2 === 0 ? "hour-start" : "half-hour";
    const cell = el(
      "td",
      `slot-cell ${borderCls} ${isNow ? "now-cell" : ""}`.trim()
    );
    cell.dataset.day = day;
    cell.dataset.idx = String(idx);
    cell.style.background = meta.color;
    const dayLabel = t.days[day] || day;
    cell.title = `${dayLabel} ${formatSlotRange(idx)} · ${this._presetLabel(zone, val, t)}`;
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
          this._buildSlotCell(day, idx, daySlots[idx], zone, t, isNow)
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
      this._draftWeekly = cloneWeekly(zone.weekly_schedule);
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
    card.appendChild(this._buildPalette(t, zone));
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

class SzhScheduleCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._editor = document.createElement(EDITOR_TAG);
    this.shadowRoot.appendChild(this._editor);
  }

  setConfig(config) {
    this._editor.setConfig(config);
  }

  set hass(hass) {
    this._editor.hass = hass;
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
  align-items: center;
  gap: 12px;
  height: 56px;
  padding: 0 16px;
  background: var(--app-header-background-color, var(--primary-color));
  color: var(--app-header-text-color, #fff);
  font-size: 1.15rem;
  font-weight: 500;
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
    this._editor = null;
    this._menuBtn = null;
    this._titleEl = null;
  }

  set hass(hass) {
    this._hass = hass;
    this._ensureRendered();
    if (this._editor) this._editor.hass = hass;
    if (this._menuBtn) {
      this._menuBtn.hass = hass;
      this._menuBtn.narrow = this._narrow;
    }
    if (this._titleEl) {
      this._titleEl.textContent = `Smart Zone Heating — ${getLangStrings(hass).title}`;
    }
  }

  set narrow(narrow) {
    this._narrow = Boolean(narrow);
    if (this._menuBtn) this._menuBtn.narrow = this._narrow;
  }

  _ensureRendered() {
    if (this._rendered || !this.shadowRoot) return;
    this._rendered = true;
    this.shadowRoot.appendChild(el("style", "", PANEL_STYLES));

    const topbar = el("div", "topbar");
    const menuBtn = document.createElement("ha-menu-button");
    menuBtn.hass = this._hass;
    menuBtn.narrow = this._narrow;
    this._menuBtn = menuBtn;
    topbar.appendChild(menuBtn);

    this._titleEl = el("div", "", "Smart Zone Heating");
    topbar.appendChild(this._titleEl);
    this.shadowRoot.appendChild(topbar);

    const content = el("div", "content");
    this._editor = document.createElement(EDITOR_TAG);
    this._editor.setConfig({});
    if (this._hass) this._editor.hass = this._hass;
    content.appendChild(this._editor);
    this.shadowRoot.appendChild(content);
  }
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
