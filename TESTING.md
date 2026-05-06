# Testing Guide

## Frontend (Vitest)

### Requirements
- Node.js 18+
- Dependencies installed: `npm install` (inside `frontend/`)

### Run tests

```bash
cd frontend

# Run all tests once (CI mode)
npm test

# Watch mode (development)
npm run test:watch

# Coverage report
npm run test:coverage
```

### Test files

| File | Coverage |
|---|---|
| `src/__tests__/api.test.ts` | API client, retry logic |
| `src/__tests__/hooks.test.ts` | `useDebounce` hook |
| `src/__tests__/dashboard.test.tsx` | Dashboard page render |
| `src/__tests__/asset-detail.test.tsx` | Asset detail page |
| `src/__tests__/scenario.test.tsx` | Scenario simulator form |
| `src/__tests__/alerts.test.tsx` | Alerts list, mark-read |
| `src/__tests__/portfolio.test.tsx` | Portfolio page |
| `src/__tests__/analyst.test.tsx` | AI analyst chat |

All tests use mocked API calls — no backend required.

---

## Backend (pytest)

### Requirements
- Python 3.12+
- PostgreSQL running locally
- Test database created

```bash
# Create test database
psql -U postgres -c "CREATE DATABASE market_intel_test;"

# Install test dependencies
pip install -r requirements-test.txt
```

### Run tests

```bash
# From the project root (Stock/)

# Run all tests
pytest

# With coverage
pytest --cov=app --cov-report=term-missing

# Single module
pytest tests/test_health.py -v
```

### Environment

Tests use a separate PostgreSQL database (`market_intel_test`). The `conftest.py` sets these env vars before importing app code:

| Variable | Test value |
|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://postgres:postgres@localhost:5432/market_intel_test` |
| `SYNC_DATABASE_URL` | `postgresql+psycopg2://postgres:postgres@localhost:5432/market_intel_test` |
| `SCHEDULER_ENABLED` | `false` |
| `CACHE_ENABLED` | `false` |

Override defaults by exporting variables before running:
```bash
export DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/market_intel_test
pytest
```

### Test files

| File | Coverage |
|---|---|
| `tests/test_health.py` | Health endpoints |
| `tests/test_forecasts.py` | Forecast generation, retrieval |
| `tests/test_scenario.py` | Scenario engine, overrides |
| `tests/test_factor_relations.py` | Factor CRUD |
| `tests/test_alerts.py` | Alert list, mark-read |
| `tests/test_backtests.py` | Backtest evaluation |
| `tests/test_portfolio.py` | Portfolio CRUD, analysis |

### How it works

- **DB schema**: `alembic upgrade head` runs against `market_intel_test` at session start, applying all migrations including named constraints.
- **Isolation**: `clean_db` fixture truncates all tables with `RESTART IDENTITY CASCADE` after every test.
- **No external calls**: `generate_explanation` (OpenAI) and `detect_forecast_alerts` are mocked with `AsyncMock`.
- **Scheduler**: APScheduler `start()` is patched to no-op — no background jobs run.

---

## CI example

```yaml
# .github/workflows/test.yml
jobs:
  frontend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: { node-version: "20" }
      - run: npm ci
        working-directory: frontend
      - run: npm test
        working-directory: frontend

  backend:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:16
        env:
          POSTGRES_PASSWORD: postgres
          POSTGRES_DB: market_intel_test
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -r requirements.txt -r requirements-test.txt
      - run: pytest --cov=app
```
