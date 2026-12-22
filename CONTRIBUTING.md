# Contributing to Smart Zone Heating

Thank you for your interest in improving **Smart Zone Heating** (`smart_zone_heating`)!

## Ways to Contribute

- **Report a bug:** Open an issue using the [Bug Report form](.github/ISSUE_TEMPLATE/bug_report.yml) and include your Home Assistant version, integration version, configuration summary, and relevant logs.
- **Suggest a feature:** Open an issue using the [Feature Request form](.github/ISSUE_TEMPLATE/feature_request.yml).
- **Report a security vulnerability:** Do **not** open a public issue. Follow the [Security Policy](.github/SECURITY.md).
- **Submit code, translations, or documentation:** Fork the repository and open a Pull Request targeting the **`develop`** branch.

## Branching & Pull Request Workflow

1. Target all feature, bugfix, translation, and documentation PRs against **`develop`** (never directly against `main`).
2. Fill out the [Pull Request Template](.github/PULL_REQUEST_TEMPLATE.md) in **English**.
3. Keep PRs focused, clean, and accompanied by automated tests when changing integration logic.

## Local Development & Quality Checks

The project targets **Home Assistant `>= 2026.12.2`** and **Python `3.14.10`** and provides a containerized test setup inside `.dev-tools/`:

```powershell
# Run full local quality gate (syntax compile, Ruff checks, pytest suite & coverage)
docker compose -f .dev-tools/docker-compose.test.yml run --rm test-runner

# Run strict Ruff check matching CI (.ruff.toml)
docker run --rm -v "${PWD}:/workspace" -w /workspace szh-dev-test-runner:2026.12.2 ruff check --config .ruff.toml custom_components/smart_zone_heating
```

Optional live Home Assistant sandbox (`http://localhost:8123`):

```powershell
docker compose -f .dev-tools/docker-compose.test.yml --profile sandbox up -d ha-sandbox
```

## Integration & Code Standards

- **Translations & Hassfest:** Keep `custom_components/smart_zone_heating/strings.json`, `translations/en.json`, and `translations/it.json` synchronized. Never put literal `http://` or `https://` URLs in translation strings (use `{doc_url}` placeholders via `build_doc_url()`).
- **Configuration UI:** All system and zone settings live in the Setup Wizard and Options Flow (Gear menu) — avoid adding `EntityCategory.CONFIG` entities.
- **Frontend Safety (`frontend/szh-schedule-card.js`):** Build DOM nodes safely with `document.createElement` and `textContent`; avoid `innerHTML` and keep functions small and readable.
- **Documentation:** Update `README.md`, `docs/EN.md`, `docs/IT.md`, and `CHANGELOG.md` (in English) when user-facing behavior changes.
- **Code Style & Analysis:** Keep changes clean against Ruff (`.ruff.toml`), Super-Linter, CodeQL, Hassfest, HACS validation, and SonarCloud quality gates.
