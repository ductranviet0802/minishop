# VPS runbook

## Configure and start

On a VPS with Docker Engine, Compose v2, and Python 3, put the source and dependency lockfiles in a project directory. Generate a Compose configuration and unique password files once per class or group.

```sh
python3 scripts/init_env.py --project minishop --port 8000
docker compose up -d --build --wait --wait-timeout 120
docker compose ps
docker compose logs --tail=100 bootstrap api
curl --fail --silent --show-error http://127.0.0.1:8000/health/ready
```

The provision credential initializes PostgreSQL and allows bootstrap to manage roles. The owner role runs Alembic and the lab seed. Only the runtime credential is mounted into the API. Keep secret files and backups under restricted filesystem permissions, outside source control. Use `--no-lab` at initialization when you want an empty database without the lab fixture.

To reach the default loopback listener from a workstation, run `ssh -L 8000:127.0.0.1:8000 user@VPS` and open <http://localhost:8000/docs>. For classroom access over the network, put the service behind an authenticated HTTPS reverse proxy or on a private network. Apply the same access policy to `/docs`, `/openapi.json`, `/static/swagger/`, and `/api/v1/`. For password-based access, configure password hashes in the proxy and keep shared credentials out of Swagger. Keep the API container port bound to loopback and PostgreSQL on the private Compose network.

Give each group a distinct Compose project name, port, and secret directory. The Compose project name determines the volume. Save each group's generated environment file and pass it with `docker compose --env-file <file>` when operating across groups.

```sh
python3 scripts/init_env.py --project minishop-group-b --port 8001 --env-file .env.group-b
docker compose --env-file .env.group-b up -d --build --wait --wait-timeout 120
```

## Smoke check and stop

```sh
curl --fail --silent --show-error http://127.0.0.1:8000/health/ready
curl --fail --silent --show-error http://127.0.0.1:8000/docs -o /dev/null
curl --fail --silent --show-error http://127.0.0.1:8000/openapi.json -o /dev/null
curl --fail --silent --show-error http://127.0.0.1:8000/api/v1/products
```

Use Swagger's **Try it out** with `GET /products` for a browser smoke check. Run write exercises against an isolated practice group. Use `docker compose down` to stop while retaining the named volume.

## Backup and restore rehearsal

Keep the dump with the corresponding source revision and back up the project's environment and secret files separately. The PostgreSQL environment marker belongs to the target stack. It is excluded from the dump so that an isolated restore keeps its own marker.

```sh
umask 077
docker compose exec -T db pg_dump -U minishop_provision -d minishop --format=custom \
  --exclude-table=public.minishop_environment > minishop.dump
```

On an isolated Compose deployment with its own project, port, volume, and secrets, start the stack at the source revision that produced the dump, stop request traffic, and restore into that deployment. From the restore deployment's directory and environment, run:

```sh
docker compose stop api
docker compose exec -T db pg_restore -U minishop_owner -d minishop --no-owner --no-acl \
  --clean --if-exists --single-transaction --exit-on-error < /secure/path/minishop.dump
docker compose run --rm bootstrap
docker compose up -d --wait api
```

Run the smoke checks on the restore port. Read a known item, cart, and order from the source backup and verify their IDs, totals, and statuses. Record the backup and restore result before upgrading the source stack.

## Update and roll back

1. Take a backup and verify it in the isolated restore deployment.
2. Retain the previous source revision and runtime image. Keep the same environment file and Compose project for the upgrade.
3. Stop the API before a migration that may be incompatible with the running version. Update the source and run `docker compose up -d --build --wait --wait-timeout 120`.
4. Check bootstrap and API logs, then run the smoke checks. To roll back with a compatible schema, redeploy the previous source revision. For an incompatible schema, stop requests and restore the verified pre-upgrade dump into a fresh Compose project using the matching source revision. Smoke-test the restored project and point the proxy or tunnel to its port. This rolls back data to the time of the dump.

Rehearse a PostgreSQL major-version upgrade and restore separately. For password rotation, change the PostgreSQL role password and its secret together under a maintenance window. Updating the initialization password file alone does not change the administrator password of an existing PostgreSQL volume.

## Reset a selected lab

Reset discards customer, cart, and order changes and restores the fixture baseline for the named lab. Announce downtime and back up any work the class needs. Use the project environment file for the group being reset.

```sh
python3 scripts/reset_lab.py --env-file .env --project minishop --confirm-project minishop --actor instructor
```

The command quiesces the selected API and verifies lab mode and the database marker before resetting. Use the smoke checks when it returns. Ordinary restarts retain student data. Use `docker compose down --volumes` only when intentionally decommissioning that project's data.
