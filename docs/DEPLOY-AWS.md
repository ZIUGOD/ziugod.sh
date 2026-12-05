# Deploying to AWS

Status: the project is deployment-ready (container image, health check, environment-driven config). Nothing here has been run on AWS yet; treat the AWS steps as a checklist to validate, not a tested recipe.

## What the repository provides

| Piece | File | Notes |
| --- | --- | --- |
| Container image | `Dockerfile` | Python 3.13 slim, non-root user, static files collected at build time |
| Entrypoint | `docker/entrypoint.sh` | Runs migrations, then Gunicorn in the foreground |
| Health check | `GET /healthz/` | Returns `200 ok`, no database access, works with any Host header and over plain HTTP, so load balancers can probe it |
| Config | environment variables | See `.env.example`; the environment always overrides defaults |
| Build context filter | `.dockerignore` | Keeps `.env`, databases, `venv` and tooling out of the image |

## The one decision that matters: SQLite

The app uses SQLite, which is a single file. That constrains the architecture:

- **Run exactly one instance.** Two instances would each have their own database.
- **The file must live on storage that survives restarts.** The image expects a volume at `/data` (`DATABASE_PATH=/data/db.sqlite3`).
- Services without persistent disks (for example AWS App Runner) would lose the database on every deploy. Do not use them with SQLite.
- SQLite on network file systems (EFS/NFS) has file-locking problems and is not recommended.

Recommended path for a first deployment: **one EC2 (or Lightsail) instance running the container, with the database on an EBS volume mounted at `/data`**, and regular backups.

If you later need several instances or managed backups, move to PostgreSQL on RDS. That needs a code change (database settings and a driver) and is not done yet.

## Checklist

1. **Build the image locally** and confirm it starts (see "Local container test").
2. **Create the instance** (a small one is enough to start), attach an EBS volume and mount it at a host path, for example `/srv/ziugod-data`.
3. **Push the image** to Amazon ECR, or build it on the instance.
4. **Set the environment** (never bake secrets into the image):
   - `SECRET_KEY`: a new random key.
   - `ALLOWED_HOSTS`: your domain, for example `ziugod.site,www.ziugod.site`.
   - `CSRF_TRUSTED_ORIGINS`: the same domains with `https://`.
   - `USE_X_FORWARDED_PROTO=true` when TLS ends at a proxy or load balancer (otherwise you get a redirect loop).
   - Optional: `WEB_CONCURRENCY`, `GUNICORN_THREADS`, `GUNICORN_TIMEOUT`, `LOG_LEVEL`.
5. **Run the container** with the volume mounted: `-v /srv/ziugod-data:/data -p 8000:8000`. Use a restart policy so it comes back after a reboot.
6. **Terminate TLS in front of it**, either an Application Load Balancer with an ACM certificate or a reverse proxy such as Caddy on the same host. The app redirects HTTP to HTTPS, so the proxy must send `X-Forwarded-Proto`.
7. **Point the load balancer health check at `/healthz/`.** Do not use `/`, which redirects.
8. **DNS:** point the domain (the repository `CNAME` is `ziugod.site`) at the load balancer or the instance.
9. **Create the first account** inside the container: `python manage.py createsuperuser`. There is no public sign-up.
10. **Back up** `/data/db.sqlite3` regularly (EBS snapshots, or `sqlite3 db.sqlite3 ".backup 'file'"` copied to S3).
11. **Security group:** open 80/443 to the world, keep 8000 closed except from the load balancer, and avoid exposing SSH publicly.

## Rate limits

Three layers, from cheapest to strictest:

| Layer | Where | Stops | Cost |
| --- | --- | --- | --- |
| Browser brake | `static/core/js/brake.js` | Double submits and click bursts of honest visitors. Not scripts, bots or the reload key | None on the server |
| nginx | `deploy/nginx/ziugod.conf.template` | Too many requests or connections from one address, refused with 429 before Python | A little CPU on the same machine |
| Sign-in limit | `features/security` | Password guessing, on the site and in the admin | A query per sign-in attempt |

`deploy/docker-compose.yml` runs the app and nginx together; its defaults are the limits, each overridable through the environment. **The nginx configuration has not been run yet**: try it before relying on it (`docker compose up --build`, then `docker compose exec nginx nginx -t`).

- **`TRUSTED_PROXIES` must match the setup.** It is the number of proxies in front of the app. Leave it at `0` behind a proxy and every visitor shares one sign-in limit; raise it with no proxy and visitors can forge their address. The compose file sets `1`.
- **TLS.** nginx here listens in plain HTTP. With a load balancer or CDN ending TLS in front of it, set `REAL_IP_FROM` to its address range and `FORWARDED_PROTO='$http_x_forwarded_proto'`, and do not leave port 80 open to anyone else. Without one, add certificates and a `listen 443 ssl` server to the template.
- **With a load balancer and no nginx**, the equivalent of layer 2 is AWS WAF rate-based rules, billed separately.
- None of this stops a large distributed attack; that needs protection at the edge (a CDN or WAF).

## Local container test

Requires Docker. Run from the repository root:

```bash
docker build -t ziugod .
docker run --rm -p 8000:8000 -v ziugod-data:/data \
  -e SECRET_KEY=local-test-key \
  -e ALLOWED_HOSTS=localhost \
  -e SSL_REDIRECT=false \
  ziugod
curl -i http://localhost:8000/healthz/
```

`SSL_REDIRECT=false` is only for this local test over plain HTTP. Never set it on a real deployment.

## Environment reference

| Variable | Purpose | Default |
| --- | --- | --- |
| `SECRET_KEY` | Django secret (required) | none |
| `ALLOWED_HOSTS` | Accepted hosts, comma separated (required) | none |
| `CSRF_TRUSTED_ORIGINS` | Origins with scheme | none |
| `USE_X_FORWARDED_PROTO` | Trust the proxy's HTTPS header | `false` |
| `SSL_REDIRECT` | HTTPS redirect and secure cookies | `true` |
| `HSTS_SECONDS` | HSTS max-age | one year |
| `DATABASE_PATH` | SQLite file | `/data/db.sqlite3` in the image |
| `HEALTHCHECK_PATH` | Health check path | `/healthz/` |
| `PORT`, `WEB_CONCURRENCY`, `GUNICORN_THREADS`, `GUNICORN_TIMEOUT` | Gunicorn tuning | `8000`, `2`, `2`, `30` |

Everything else (page size, site texts, limits) is documented in `.env.example`.

## Not done yet

- A CI job that builds the image and a pipeline that pushes it to ECR.
- Infrastructure as code (Terraform or CloudFormation).
- Centralized logs (CloudWatch). The container writes logs to stdout, so the Docker `awslogs` driver or an agent can collect them.
- PostgreSQL support.
