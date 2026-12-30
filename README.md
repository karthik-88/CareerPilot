# CareerPilot

CareerPilot is a Python job-search assistant with a FastAPI API, a browser UI,
and a Gemini tool-calling agent. It supports a fictional local demo catalog and
configurable live Greenhouse and Lever job boards. `/meta` and the
`X-CareerPilot-Data-Mode` header identify which catalog is active.

## Local development

Use Python 3.10 or newer:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

For a quick local run, configure Gemini and an operator-issued API token:

```bash
export GEMINI_API_KEY="your-gemini-api-key"
export CAREERPILOT_API_KEYS='{"replace-with-a-long-random-token":"user-1"}'
export CAREERPILOT_CORS_ORIGINS="http://localhost:3000"
export CAREERPILOT_DATABASE_PATH="./careerpilot.sqlite3"
uvicorn app.api:app --reload
```

Open `http://localhost:8000/app`. API tokens must be 32-512 ASCII characters;
generate them with a cryptographically secure generator, for example
`python -c 'import secrets; print(secrets.token_urlsafe(32))'`. The browser
keeps a manually entered token in page memory only. API token configuration is
a development/legacy option; production browser sign-in should use OIDC.

The local SQLite database is created automatically. For PostgreSQL, set
`CAREERPILOT_DATABASE_URL` and apply migrations with
`python -m alembic upgrade head` before starting the API.

## Container deployment

The repository includes a Docker image and a Docker Compose setup for the API,
PostgreSQL, Redis, and data-retention worker. Copy `.env.example` to `.env`,
replace every placeholder, and set a random hexadecimal PostgreSQL password
(for example, generate one with `openssl rand -hex 32`).

Register a confidential OIDC client with your identity provider. Set the exact
redirect URI to `https://<your-host>/auth/callback`; configure the issuer,
client ID, client secret, session secret (at least 32 characters), and Gemini
key in `.env`. Never commit `.env` or provider credentials. The example uses
placeholder values and is not deployable as-is.

```bash
docker compose up --build -d
```

Place the service behind an HTTPS ingress/reverse proxy, restrict database and
Redis to a private network, and configure provider-managed encrypted backups.
The Compose file is a portable starting point; it does not provision cloud
accounts, TLS certificates, domain names, or a free hosting plan. Hosting,
database, Redis, Gemini, and job-source terms/costs must be reviewed for the
chosen platform.

To enable live listings, configure comma-separated board identifiers in
`CAREERPILOT_GREENHOUSE_BOARDS` and/or `CAREERPILOT_LEVER_SITES`, set
`CAREERPILOT_JOB_DATA_MODE=live`, and confirm the selected boards' terms permit
this use. Start the optional periodic synchronizer:

```bash
docker compose --profile live-jobs up --build -d
```

For a one-time sync in a running local environment, use
`python -m app.data.ingest_jobs`. Sync failures are logged and do not silently
replace a healthy catalog with partial results. The initial API deployment
applies Alembic migrations before serving traffic.

## Identity, data, and operations

- **OIDC:** The browser uses server-side Authorization Code login and a signed,
  HTTP-only session cookie. The cookie contains a pseudonymous user key, not
  access tokens or profile details. HTTPS-only cookies are enabled when
  `CAREERPILOT_ENV=production`. OIDC API bearer tokens must be signed JWTs;
  configure `CAREERPILOT_OIDC_AUDIENCE` if the token audience differs from the
  client ID. Opaque API access tokens are not accepted. The UI and session
  requests should use the same origin. Operator-issued API keys remain
  supported for integrations and local development.
- **CORS:** `CAREERPILOT_CORS_ORIGINS` is a comma-separated list of exact
  HTTP(S) origins; wildcards, paths, and credentials in origins are rejected.
- **Database:** `CAREERPILOT_DATABASE_URL` selects PostgreSQL in deployment.
  `CAREERPILOT_DATABASE_PATH` remains available for single-instance SQLite
  development. Schema changes are tracked under `migrations/`; production
  startup runs `alembic upgrade head`. The application does not encrypt stored
  data; use encrypted managed storage and protect database access.
- **Rate limits:** Chat is limited per user (`CAREERPILOT_CHAT_RATE_LIMIT_PER_MINUTE`,
  default `10`). Redis is used when configured; without Redis, the database
  limiter supports the local SQLite development setup. Production readiness
  requires Redis with PostgreSQL.
- **Retention and deletion:** Chat stores at most 50 messages per conversation
  and sends at most the latest 12 to the agent. The maintenance service removes
  chat older than `CAREERPILOT_CHAT_RETENTION_DAYS` (default 90). `DELETE
  /account` deletes the authenticated user's shortlist, chat, and rate-limit
  records. Resume uploads and extracted text are not persisted.
- **Observability:** Each response includes `X-Request-ID`; JSON request logs
  and Prometheus counters/latencies are available. `/metrics` is disabled
  unless `CAREERPILOT_METRICS_TOKEN` is configured, then requires that bearer
  token. Keep the metrics route private to the monitoring network.
- **Backups:** `sh scripts/backup-postgres.sh` creates a protected local
  PostgreSQL dump from Compose. Store backups outside the application host,
  encrypt them, define a recovery-point objective, and test restores in a
  separate environment before relying on them.

Optional controls:

- `CAREERPILOT_GEMINI_MODEL` (default `gemini-3.5-flash-lite`)
- `CAREERPILOT_GEMINI_TIMEOUT_MS` (default `20000`)
- `CAREERPILOT_JOB_SYNC_INTERVAL_SECONDS` (default `3600`; minimum `60`)
- `CAREERPILOT_CHAT_RETENTION_DAYS` (default `90`)
- `CAREERPILOT_METRICS_TOKEN` (unset disables `/metrics`)

## API endpoints

- `GET /app` serves the browser UI; `GET /` links to API docs and liveness.
- `GET /health` is a liveness check. `GET /health/ready` checks database
  schema, authentication, rate limiting, configured live sources, and Gemini
  configuration without making a billable Gemini request.
- `GET /meta` reports demo/live data mode and its notice.
- `GET /jobs`, `GET /jobs/{job_id}`, and `POST /jobs/filter` search the active
  catalog. List endpoints support bounded `limit` and `offset` pagination.
- `POST /resume/analyze` requires authentication and a PDF of at most 5 MB.
  Text-based PDFs up to 50 pages are supported; OCR is not. Analysis reports
  matches against the active catalog.
- `GET /shortlist`, `POST /shortlist/{job_id}`, and
  `DELETE /shortlist/{job_id}` require authentication.
- `POST /chat` requires authentication and returns a `conversation_id` for
  follow-up requests. `DELETE /chat/{conversation_id}` deletes that chat.
- `GET /auth/login`, `/auth/callback`, `/auth/me`, and
  `POST /auth/logout` provide OIDC browser sign-in when configured.
- `DELETE /account` deletes the authenticated user's stored CareerPilot data.

## Development and CI

```bash
python -m pytest -q
ruff check --select E,F --per-file-ignores 'tests/test_agent.py:F841' app tests migrations
mypy --ignore-missing-imports app/data/models.py app/data/store.py \
  app/data/job_repository.py app/data/job_sources.py
```

CI tests Python 3.10, 3.12, and 3.14, and has a separate PostgreSQL/Redis
integration job that applies migrations and exercises persistence and shared
rate limiting.

## Remaining production gates

- Configure real board identifiers and verify the providers' terms and data
  freshness expectations before enabling live ingestion.
- Supply actual OIDC and Gemini credentials through the deployment platform's
  secret manager; the repository contains placeholders only.
- Choose a hosting provider, TLS ingress, managed PostgreSQL/Redis, backup
  retention, alert destinations, and operational owners. Those account-level
  resources cannot be created from this repository.
- Job applications are not submitted, employer systems are not integrated,
  and resume OCR is not implemented.
