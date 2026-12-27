# CareerPilot

CareerPilot is a Python job-search assistant with a FastAPI API and a Gemini
tool-calling agent. **The current job records are fictional demo data, not real
vacancies.** The API identifies this with `/meta` and the
`X-CareerPilot-Data-Mode: demo` response header.

## Run locally

Use Python 3.10 or newer:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

Configure the Gemini key, one or more API tokens, and the allowed browser
origins before starting the API:

```bash
export GEMINI_API_KEY="your-gemini-api-key"
export CAREERPILOT_API_KEYS='{"replace-with-a-long-random-token":"user-1"}'
export CAREERPILOT_CORS_ORIGINS="http://localhost:3000"
export CAREERPILOT_DATABASE_PATH="./careerpilot.sqlite3"
uvicorn app.api:app --reload
```

Generate API tokens with a cryptographically secure generator, for example
`python -c 'import secrets; print(secrets.token_urlsafe(32))'`. Map each token
to a stable, non-sensitive user ID in `CAREERPILOT_API_KEYS`. Send the token as
`Authorization: Bearer <token>` when calling `/shortlist` or `/chat`. Job
browsing and health endpoints are public. Authentication fails closed if no
API tokens are configured.

`CAREERPILOT_CORS_ORIGINS` accepts a comma-separated list of exact HTTP(S)
origins. It defaults to no browser origins and rejects `*`. Use HTTPS origins
in deployed environments. `CAREERPILOT_DATABASE_PATH` should point to durable
storage; the default is `./careerpilot.sqlite3`.

Optional controls:

- `CAREERPILOT_CHAT_RATE_LIMIT_PER_MINUTE` (default `10` per user)
- `CAREERPILOT_GEMINI_MODEL` (default `gemini-3.5-flash-lite`)
- `CAREERPILOT_GEMINI_TIMEOUT_MS` (default `20000`)

## API endpoints

- `GET /health` is a liveness check.
- `GET /health/ready` checks local database, authentication, and Gemini-key
  configuration. It does not make a billable Gemini request.
- `GET /meta` describes the current data mode.
- `GET /jobs`, `GET /jobs/{job_id}`, and `POST /jobs/filter` browse the demo
  listings.
- `GET /shortlist`, `POST /shortlist/{job_id}`, and
  `DELETE /shortlist/{job_id}` require a bearer token.
- `POST /chat` requires a bearer token and returns a `conversation_id` for
  follow-up requests. Supply that ID in later chat requests. Delete a
  conversation with `DELETE /chat/{conversation_id}`.

Chat messages are stored in SQLite, scoped to the token's user ID, and limited
to the latest 50 messages per conversation. The agent receives at most the most
recent 12 messages as context. The database is not encrypted by this app;
protect its storage and backups, and delete conversations users no longer
need.

## Development

Run the test suite:

```bash
python -m pytest tests/ -q
```

CI installs dependencies from `requirements-dev.txt` and runs the same suite.

## Current limitations

- Job listings are fictional and in-memory. A permitted, real job source must
  be selected and integrated before this can be used for live job search.
- Bearer tokens are provisioned by the operator; this is not a user signup,
  OAuth, or identity-provider integration.
- SQLite is suitable for a single service deployment with durable shared
  storage. Multi-region or horizontally scaled deployments need a shared
  database and coordinated rate limiting.
- There is no frontend, resume ingestion, application submission, or employer
  integration yet.
