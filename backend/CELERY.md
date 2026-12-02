# Run API, Redis and Celery worker

1. Copy `.env.example` to `.env` and fill in the OAuth/JWT values.
2. PostgreSQL starts as part of Compose. Its database, user and password default to `devpulse`, `postgres` and `12345`, matching the existing `DATABASE_URL`. The database is published on host port `5433` for local development and stored in the `postgres_data` volume.
3. Set `FLOWER_BASIC_AUTH` in `.env` to a username and a strong password. Flower is published only on `127.0.0.1:5555`.
4. Start services with `docker compose up --build`.
5. Apply database migrations from the API container: `docker compose exec api python -m alembic upgrade head`.
6. Open Flower at `http://127.0.0.1:5555` and sign in with the credentials from `FLOWER_BASIC_AUTH`.

Repository analyses are queued in Redis and processed by the Celery worker. The worker reads the linked user's GitHub token from the database; credentials are not sent through the task queue. Flower monitors task events and worker health. Its default local-only credentials are for development; set your own value in `.env`. If another PostgreSQL container is already using host port `5433`, stop it before starting this Compose stack.
