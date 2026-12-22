# Accessibility Statement

**Smart Zone Heating** aims to provide an understandable, usable Home Assistant experience for managing multi-zone heating across both configuration flows and dashboard views.

## Supported Environments

- **Home Assistant Core / Frontend `>= 2026.12.2`** across modern desktop and mobile browsers, as well as the official Home Assistant Companion App (iOS and Android).
- **Configuration & Management Flows:** Setup Wizard, 5-section Options Flow, Diagnostics, and Repairs leverage Home Assistant's native UI controls and selectors.
- **Custom Frontend Views:** Dedicated dual-tab sidebar panel (`<szh-schedule-panel>` with Overview & Weekly Schedule) and Lovelace card (`custom:szh-schedule-card`).
- **Languages:** Bilingual user interface and documentation in **English** and **Italian**.

## Current Accessibility Practices

- Uses native `<button type="button">` and `<select>` controls for view switching, toggles, quick actions, and schedule saving inside the custom frontend module.
- Respects Home Assistant theme CSS custom properties (such as `--primary-text-color`, `--secondary-text-color`, `--primary-color`, `--divider-color`, and `--error-color`) for light and dark themes.
- Provides descriptive `title` tooltips on each day row header and 30-minute cell in the `7×48` weekly grid.

## Known Limitations

- The `7×48` weekly schedule grid (`td.slot-cell` and `td.day-cell` in `frontend/szh-schedule-card.js`) currently relies primarily on pointer/click interactions for painting half-hour blocks and lacks full keyboard navigation and ARIA grid semantics across all 336 cells.
- A formal end-to-end WCAG 2.1 AA screen-reader audit of the custom Shadow DOM views has not yet been completed.

## Reporting Accessibility Barriers

If you encounter an accessibility barrier or usability issue with the custom sidebar panel, Lovelace card, entity naming, or translations, please open an issue on our [GitHub Issue Tracker](https://github.com/pasmimmo/ha-smart-zone-heating/issues) describing:

1. Your browser or Companion App platform and assistive technology (if any).
2. The screen or UI element affected (for example Overview tab, Weekly Grid, or Options Flow).
3. What happened and what behavior would help resolve the barrier.
