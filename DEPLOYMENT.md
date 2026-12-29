# Deployment

```
internet ── 443, TLS ──> caddy ──> frontend (nginx) ──/api──> backend (API)
```

Only Caddy is reachable from outside. The page and the API share one HTTPS address, so submitted records and returned scores are always encrypted and no cross-origin rules are needed. The files are `deploy/docker-compose.yml`, `deploy/Caddyfile` and `src/frontend/nginx.conf`.

## Set up a server

1. Point a host name at the server. Caddy needs one to obtain a certificate.
2. Allow inbound ports 80 and 443 only. Close 8000, which older setups opened for the API.
3. Copy the `deploy/` folder to the server and create `deploy/.env`:

   ```
   NADTFE_DOMAIN=dashboard.example.com
   NADTFE_MODEL_MANIFEST_SHA256=<hash of the approved manifest, see docs/MODEL_RELEASES.md>
   ```

4. Stop the containers of an older setup, then start this one from `deploy/`:

   ```bash
   docker compose up -d
   ```

5. Check it: `curl https://<your domain>/api/health` reports `"model_loaded":true`, and port 8000 no longer answers from outside.

### Moving from the plain HTTP setup

Do the steps above **before** the first release that contains this file. From that release on, the dashboard image calls `/api` on its own address and needs a container named `backend` on the same Docker network. If Watchtower puts the new image into the old setup, the dashboard loads but cannot reach the API.

## Releases

A push to `main` runs every test, builds both images from that commit, pushes them as `sha-<commit>`, and only then moves both `latest` tags. Any failure leaves `latest` where it was. Watchtower picks up the change.

The two tags live in two repositories, so there are a few seconds in which only one has moved. If Watchtower polls in that moment it updates the other container on its next poll.

Each run keeps a `release.json` with the commit, both digests, the pair it replaced and the model manifest's hash.

### Roll back

The replaced pair stays available under `rollback-<commit>`, where `<commit>` is the release being undone. Any earlier release is available as `sha-<commit>`. One setting moves both images:

```bash
NADTFE_TAG=rollback-<commit> docker compose up -d
```

Put `NADTFE_TAG` in `.env` to stay there. If that release had a different model, set its manifest hash too. The images published before this workflow have no manifest check and expect the old plain HTTP setup.

## Capacity limits

These are the approved budgets for a public demo on a small server (approved 2026-12-28). Check that the server has at least 1 CPU and 768 MB to spare for the API. One record takes about 10 to 30 ms of one CPU.

| Limit | Value | Where | When exceeded |
|---|---|---|---|
| Scoring requests per visitor | 5 per second, bursts of 20 | `nginx.conf` | 429 |
| Simultaneous API requests per visitor | 8 | `nginx.conf` | 429 |
| Request size | 16 KB (a record is under 1 KB) | Caddy, nginx, `NADTFE_MAX_BODY_BYTES` | 413 |
| Time to answer | 10 s | `nginx.conf` | 504 |
| Records scored at once | 2 | `NADTFE_MAX_ACTIVE` | wait |
| Records waiting | 16, for up to 2 s | `NADTFE_MAX_WAITING`, `NADTFE_MAX_WAIT_SECONDS` | 503 with `Retry-After` |
| Open connections to the API | 64 | `Dockerfile.backend` | 503 |
| CPU, memory, processes | 1 CPU, 768 MB, 128 | `deploy/docker-compose.yml` | container limit |

Refused work never reaches the model. The API cannot interrupt a record it has started to score, so a cancelled request keeps its slot until that record is done.
