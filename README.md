# IntelSync AI

Lead discovery and verification for the Services Export Promotion Council (SEPC). It helps SEPC
staff find companies in SEPC's service sectors, identify the right person to contact, and see the
proof behind every fact.

## Status

The project is being rebuilt in phases. **Phases 1 to 3 are in place.**

| Phase | What it adds | State |
|---|---|---|
| 1. Foundation | Database, sign-in, roles, sectors, company register, tests, CI | Done, except checking the test set |
| 2. Pipeline | Find the website, crawl it, extract facts with quotes, classify | Done |
| 3. Contacts | People, ranking, email verification, review queue | Done |
| 4. Dashboard | Full search, company profiles with sources, CSV, Excel and PDF export | Next |
| 5. Freshness | Scheduled re-checks, change history, alerts | |
| 6. Launch | Bulk discovery, security review, deployment, user guide | |

## Run it locally

You need [Docker](https://www.docker.com/), [uv](https://docs.astral.sh/uv/) and Node.js 22.

```bash
docker compose up -d db

cd backend
cp .env.example .env
uv sync
uv run alembic upgrade head
uv run python -m app.cli invite-admin you@example.com   # prints your sign-up link
uv run uvicorn app.main:app --reload
```

Research runs in its own process. Add at least one AI key to `backend/.env`, then:

```bash
cd backend && uv run python -m app.worker
```

In another terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open the sign-up link that `invite-admin` printed. There is no default password. API documentation
is at http://localhost:8000/api/docs.

## Accounts

Nobody can register on their own. An admin creates a single-use invitation link on the Admin page
and sends it privately. Password resets work the same way.

| Role | Can do |
|---|---|
| Viewer | Read |
| Analyst | Also add companies |
| Admin | Also manage people and sectors |

If every admin is locked out, run `uv run python -m app.cli reset-password EMAIL` on the server.

## Checks

```bash
cd backend  && uv run ruff check . && uv run pytest   # uses a separate intelsync_test database
cd frontend && npm run lint && npm run build
```

CI runs the same checks on every pull request.

## Layout

| Path | Contents |
|---|---|
| `backend/app/models.py` | Database schema, and the "no fact without proof" rules |
| `backend/app/routers/` | API routes |
| `backend/app/research/` | Crawling, AI extraction, proof checking and saving |
| `backend/app/worker.py` | Runs queued research |
| `backend/migrations/` | Database migrations and the sector list |
| `backend/eval/` | Hand-checked accuracy test set, and how to check it |
| `frontend/src/` | React and TypeScript web app |

## Deployment notes

Serve the web app and the API from the same origin, with `/api` proxied to the backend. Keep
`INTELSYNC_COOKIE_SECURE` at its default of `true`, set `INTELSYNC_FRONTEND_URL`, and set
`FORWARDED_ALLOW_IPS` to your proxy's address so login limits see real client addresses.

## Team

Aanya Jain, Abhijeet Bharate, Apoorv Patil and Arpit Verma, Vishwakarma Institute of Technology,
Pune. Mentor: Dr Abhay Sinha, Director General, SEPC.

Licensed under the [MIT License](LICENSE).
