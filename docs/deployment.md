# Running IntelSync on a server

For whoever installs and looks after IntelSync. You need a Linux server with
[Docker](https://docs.docker.com/engine/install/), at least 2 GB of memory, ports 80 and 443 open,
and a domain name whose DNS record points at the server.

## Install

```bash
git clone https://github.com/arpiiitver/intelsync-ai.git && cd intelsync-ai
cp .env.production.example .env.production
chmod 600 .env.production
nano .env.production        # domain name, database password, service keys
docker compose -f compose.prod.yaml --env-file .env.production up -d --build
```

The HTTPS certificate is fetched and renewed automatically. To save typing in the commands below:

```bash
alias isync='docker compose -f compose.prod.yaml --env-file .env.production'
```

Create the first administrator. This prints a link that works once:

```bash
isync exec api python -m app.cli invite-admin you@example.org
```

Everyone else is invited from the Admin page.

## Services

| Service | Needed for | Free plan |
|---|---|---|
| [Gemini](https://aistudio.google.com/apikey) or [Groq](https://console.groq.com/keys) | All research | Yes |
| [Serper](https://serper.dev) | Finding websites, news and new companies | Trial credits |
| [Hunter](https://hunter.io) | Finding and verifying work emails | A few a month |

Google may use what is sent to Gemini's free plan to improve its products. IntelSync sends it the
text of public company pages. Use a paid plan if that is not acceptable.

After changing a key, run the `up -d` command again.

## Look after it

**Back up** every night, and keep copies on another machine. A backup holds personal details, so
protect it.

```bash
isync exec -T db pg_dump -U intelsync -Fc intelsync > intelsync-$(date +%F).dump
```

**Restore** into an empty installation:

```bash
isync stop api worker
isync exec -T db pg_restore -U intelsync -d intelsync --clean --if-exists < intelsync-2027-01-31.dump
isync up -d
```

**Update.** Back up first. Database changes are applied when the API starts.

```bash
git pull && isync up -d --build
```

**Look at problems:** `isync ps`, then `isync logs --tail 100 api worker web`.

**Every administrator locked out?** `isync exec api python -m app.cli reset-password EMAIL`

## Pages that need JavaScript

Some company sites are empty until JavaScript runs. Set `INTELSYNC_USE_BROWSER=true` and rebuild to
read them too. The image grows by about 1 GB and the server should have 4 GB of memory.

## How it is protected

- Only the web container is reachable from outside. The API and database have no open ports.
- Accounts are by invitation. Passwords are hashed with Argon2, sessions live in the database and
  end after 12 hours, and repeated wrong passwords are blocked.
- The crawler can only reach public internet addresses, including after redirects and in the
  headless browser. It follows robots.txt.
- Every change, erasure and export is recorded in the `audit_log` table with who did it.
- Opted-out people are stored only as fingerprints.

## Measuring accuracy

`backend/eval/README.md` explains how to check the test companies by hand and score the results.
