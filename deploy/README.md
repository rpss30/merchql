# Running the live demo

The demo is two containers: the web app and its own Postgres. They run on a small Ubuntu server that also hosts another project, and that project's Caddy proxy forwards the demo's address to the web app.

- **No open ports:** only the proxy can reach the web app, and only the web app can reach Postgres.
- **Memory limits:** 384 MB for the web app and 256 MB for Postgres, so the demo can't take the other project's memory. They can also use up to 256 MB and 128 MB of swap.
- **Secrets:** they live in `.env.production` on the server, which is never committed.

Unless a step says otherwise, run these commands on the server, in the folder that holds `docker-compose.yml` and `.env.production`.

## Set up a new server

You need Docker, and a Docker network that a Caddy container is already on.

1. Copy `docker-compose.yml` to the server, and `env.example` as `.env.production`.
2. Run `chmod 600 .env.production`, then fill it in. Set `EDGE_NETWORK` to the proxy's network if it isn't `joblens_edge`.
3. Start the database:

   ```bash
   docker compose --env-file .env.production up -d --wait merchql-db
   ```

4. Load the data, as described below.
5. Start the web app:

   ```bash
   docker compose --env-file .env.production up -d --wait
   ```

6. Add the address to the Caddyfile and reload Caddy. It gets the HTTPS certificate by itself.

   ```
   demo.example.com {
       request_body {
           max_size 16KB
       }
       reverse_proxy merchql-web:8000
   }
   ```

## Load the data

Run these on the computer that has the warehouses, from the repository's main folder:

```bash
deploy/load_data.sh retail_uk ssh user@server
```

```bash
deploy/load_data.sh amazon_us ssh user@server
```

Each one copies only that dataset's tables, sets up its read-only role, then checks the row counts and the role's permissions. The copy happens in one transaction, so a failed load changes nothing. It is safe to run again.

The web app reports itself as unhealthy until every dataset in `datasets.json` is loaded.

## Update the demo

If the new version adds a dataset, load its data first. The running version ignores it.

Every merge to `main` is tested, built and published by GitHub Actions. Updating the server is a separate step, done by hand.

1. In `.env.production`, set `MERCHQL_IMAGE_TAG` to the full commit ID from `main`.
2. Download that version, then switch to it. The demo is offline for a few seconds.

   ```bash
   docker compose --env-file .env.production pull merchql-web
   docker compose --env-file .env.production up -d --wait
   ```

To go back, set the previous commit ID and run the same commands. If `docker-compose.yml` changed too, put the old one back first.

## Change the daily budget or access code

Edit `.env.production`, then run the `up` command again.

- **`DEMO_DAILY_CAP`:** dollars per day for all visitors together. A question only starts if 15 cents, the most it can cost, is left. The day starts at midnight UTC.
- **`DEMO_ACCESS_CODE`:** visitors must enter this code before asking. Leave it empty to turn it off.

The limits per visitor are constants at the top of `web/store.py`.

## Read the question log

The last 20 questions, with their cost in cents and time in seconds:

```bash
docker exec merchql-web python -m sqlite3 /data/demo.db \
  "SELECT datetime(asked_at, 'unixepoch'), status, round(cost * 100, 1), round(seconds), question FROM questions ORDER BY id DESC LIMIT 20"
```

The cost of each day, in dollars:

```bash
docker exec merchql-web python -m sqlite3 /data/demo.db \
  "SELECT date(asked_at, 'unixepoch'), count(*), round(sum(cost), 2) FROM questions GROUP BY 1"
```

The log also holds each answer, its SQL and its tool calls. Questions are deleted after 30 days. IP addresses are never stored: the visitor limits use a code made with a random key that changes every day.

## Check on it

```bash
docker compose --env-file .env.production ps
docker stats --no-stream merchql-web merchql-db
docker logs --tail 50 merchql-web
free -m
```

If the server runs short of memory, stop the demo. The other project doesn't depend on it.

## Take it offline

Stop the web app. The data and question log are kept:

```bash
docker compose --env-file .env.production stop merchql-web
```

Start it again:

```bash
docker compose --env-file .env.production up -d --wait
```

To remove the demo for good, run the command below and take its address out of the Caddyfile. **`-v` permanently deletes the database and the question log.**

```bash
docker compose --env-file .env.production down -v
```
