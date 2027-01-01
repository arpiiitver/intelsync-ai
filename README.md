# IntelSync AI

Lead discovery and verification for the Services Export Promotion Council (SEPC). It helps SEPC
staff find companies in SEPC's service sectors, identify the right person to contact, and see the
proof behind every fact.

- **Finds the person to call.** Ranks a company's leaders by how useful they are to SEPC.
- **Shows its proof.** Every fact carries the words it came from and a link to the page. Anything
  the AI says that is not on the page is thrown away.
- **Says how far to trust an email.** Verified, published, uncertain or a guess, also in exports.
- **Stays current.** Re-checks companies on a schedule and raises an alert when something changes.
- **Asks when unsure.** Doubtful findings wait for a person, and research never overwrites what a
  person entered.

Guides: [using IntelSync](docs/user-guide.md), [running it on a server](docs/deployment.md).

## Status

All planned features are built. Two things are still open:

- **Accuracy has not been measured.** The goal is at least 90% correct sectors and contacts. The
  test companies in `backend/eval/` must first be checked by a person.
- **Gemini, Groq and Serper have not been tried with real keys**, only in automated tests.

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

To look around without any keys, load 18 made-up companies with
`uv run python -m app.cli load-demo`, and take them out again with `remove-demo`.

Open the sign-up link that `invite-admin` printed. There is no default password. API documentation
is at http://localhost:8000/api/docs.

## Accounts

Nobody can register on their own. An admin creates a single-use invitation link on the Admin page
and sends it privately. Password resets work the same way.

| Role | Can do |
|---|---|
| Viewer | Read and export |
| Analyst | Also add and edit companies, research, decide reviews, erase people |
| Admin | Also manage accounts and sectors, and delete companies |

If every admin is locked out, run `uv run python -m app.cli reset-password EMAIL` on the server.

## Checks

```bash
cd backend  && uv run ruff check . && uv run pytest   # uses a separate intelsync_test database
cd frontend && npm run lint && npm run build
```

CI runs the same checks on every pull request, and builds the production images.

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

## Team

Aanya Jain, Abhijeet Bharate, Apoorv Patil and Arpit Verma, Vishwakarma Institute of Technology,
Pune. Mentor: Dr Abhay Sinha, Director General, SEPC.

Licensed under the [MIT License](LICENSE).
