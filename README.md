# Recruitment & Staffing CRM

AI recruitment CRM — see [CLAUDE.md](CLAUDE.md) for rules and `docs/` for the brief and build guide.

```
backend/    Django + DRF + Celery (config/, common/, apps/<module>/)
frontend/   React (Vite) + Tailwind
infra/      MySQL users/privileges, helper scripts
docker-compose.yml   MySQL 8, Redis, Judge0, api, worker, beat (+ one-shot migrate)
```

## Run locally (Docker)

```sh
cp .env.example .env          # set your own dev passwords
docker compose up --build
```

- API health: http://localhost:8000/api/v1/health/
- Swagger: http://localhost:8000/api/docs/
- Judge0: http://localhost:2358/about

`migrate` runs once as `crm_migrate`, then `api`, `worker` and `beat` start as `crm_app`.
MySQL users are created only on the **first** start of an empty `mysql-data` volume; after
editing `infra/mysql-init.sql`, run `docker compose down -v` to recreate them.

Check that `crm_app` cannot ALTER/DROP:

```sh
docker compose exec mysql sh /crm-init/check-db-privileges.sh
```

## Frontend

```sh
cd frontend
npm install
npm run dev      # http://localhost:5173, proxies /api to :8000
npm test
```

## Backend without Docker

```sh
cd backend
python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt   # Windows
ruff check . && black --check .
pytest           # needs MySQL; set DB_USER=crm_migrate (test DB create/drop)
```

## Branches

`develop` is the integration branch. One branch per task (`feature/M4-proctoring`), PR into `develop`.
