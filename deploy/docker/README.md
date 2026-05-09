# Docker deployment

This project can run directly in Docker without installing Python dependencies on the host.

## Build

```bash
docker build -t visual-dashboard .
```

## Run

```bash
docker run -d \
  --name visual-dashboard \
  -p 8000:8000 \
  -v "$(pwd)/data:/app/data" \
  visual-dashboard
```

## Run with Docker Compose

```bash
cp .env.example .env
docker compose up -d --build
```

Stop it with:

```bash
docker compose down
```

Common variables in `.env`:

- `COMPOSE_PROJECT_NAME`: Docker Compose project name.
- `CONTAINER_NAME`: container name.
- `HOST_PORT`: host port exposed to the browser.
- `APP_PORT`: internal app port used by the Python server.

## Environment variables

- `APP_HOST`: defaults to `0.0.0.0` inside the container.
- `APP_PORT`: defaults to `8000`.

If you need to pass custom runtime variables:

```bash
docker run -d \
  --name visual-dashboard \
  -p 8000:8000 \
  -e APP_PORT=8000 \
  -v "$(pwd)/data:/app/data" \
  visual-dashboard
```

## Notes

- Mounting `data/` keeps dashboard state, users, and project config outside the container layer.
- The app connects to MySQL with `mysql+pymysql`, so the image already includes `PyMySQL`.
- If the database runs on the host machine, do not use `localhost` in the app config from inside the container. Use the host IP or Docker host alias supported by your environment.
