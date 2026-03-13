# Docker Setup — WorkNext Backend

Docker configuration for running the WorkNext backend in development and production.

## Architecture

```
┌─────────────────────────────────────────────────┐
│  docker-compose (dev / prod)                    │
│                                                 │
│  ┌───────────┐  ┌───────────┐  ┌────────────┐  │
│  │  mongo:6   │  │    app    │  │ seed-users │  │
│  │ standalone │◄─│  FastAPI  │  │  (run once)│  │
│  │  + auth    │  │ :8000     │  │            │  │
│  └───────────┘  └───────────┘  └────────────┘  │
│       ▲                                         │
│       └── init-mongo.js (first run only)        │
└─────────────────────────────────────────────────┘
```

**MongoDB runs in standalone mode** (no replica set). Authentication is enabled via `--auth`. On first start, `init-mongo.js` creates the application database user and indexes.

## Files

| File | Purpose |
|---|---|
| `Dockerfile` | Python 3.12 image with uv package manager |
| `docker-compose.dev.yml` | Development stack (exposes Mongo on :27017) |
| `docker-compose.prod.yml` | Production stack |
| `init-mongo.js` | Creates app DB user + indexes on first run |
| `nginx.conf` | Reverse proxy config (for host-level nginx) |
| `docker-entrypoint.sh` | Optional entrypoint script |
| `manage.sh` | Convenience shell script for common commands |

## Prerequisites

- Docker & Docker Compose v2+
- A `.env` file in `Backend/` (see [Environment Variables](#environment-variables))

---

## Quick Start

### 1. Create your `.env` file

```bash
# From the Backend/ directory
cp docker/.env.example .env
# Edit with your values
```

### 2. Start the stack

**Development** (Mongo exposed on localhost:27017 for Compass):
```bash
cd Backend/docker
docker compose --env-file ../.env -f docker-compose.dev.yml up -d --build
```

**Production**:
```bash
cd Backend/docker
docker compose --env-file ../.env -f docker-compose.prod.yml up -d --build
```

### 3. Verify

```bash
# Check all containers are running
docker ps

# Check MongoDB is healthy
docker logs worknext-mongo

# Check the app started
docker logs worknext-app

# Check the admin user was seeded
docker logs worknext-seed
```

### 4. Access

- **API**: http://localhost:8000
- **Docs**: http://localhost:8000/docs
- **Health**: http://localhost:8000/health

### 5. Stop

```bash
# Stop (keep data)
docker compose --env-file ../.env -f docker-compose.prod.yml down

# Stop and delete data (fresh start)
docker compose --env-file ../.env -f docker-compose.prod.yml down -v
```

---

## Environment Variables

Create `Backend/.env` with the following:

```env
# ── MongoDB ──────────────────────────────────────
MONGO_ROOT_USER=admin
MONGO_ROOT_PASSWORD=<strong-password>
MONGO_APP_USER=worknext_app
MONGO_APP_PASSWORD=<strong-password>
DATABASE_NAME=worknext

# Connection string (must NOT contain replicaSet)
MONGODB_URI=mongodb://<MONGO_APP_USER>:<MONGO_APP_PASSWORD>@mongo:27017/worknext?authSource=worknext

# ── Application ──────────────────────────────────
ENVIRONMENT=production
SECRET_KEY=<random-256-bit-hex>
JWT_SECRET_KEY=<random-256-bit-hex>

# ── CORS (comma-separated origins) ──────────────
CORS_ORIGINS=https://yourdomain.com,http://localhost:5173

# ── Rate Limiting ────────────────────────────────
RATE_LIMIT_REQUESTS=100
RATE_LIMIT_WINDOW=60

# ── Logging ──────────────────────────────────────
LOG_LEVEL=INFO

# ── Admin Seed ───────────────────────────────────
ADMIN_EMAIL=admin@yourcompany.com
ADMIN_PASSWORD=<strong-password>
ADMIN_NAME=Admin User
```

> **Important**: The `MONGODB_URI` must **not** contain `&replicaSet=rs0`. MongoDB runs in standalone mode.

> **Important**: The config reads `CORS_ORIGINS`, not `ALLOWED_ORIGINS`. Using the wrong name will fall back to `http://localhost:5173`.

---

## Services

### `mongo` — MongoDB 6 (standalone + auth)

- Runs with `--bind_ip_all --auth`
- `init-mongo.js` runs **only on first start** (empty volume) and creates:
  - An application user with `readWrite` on the app database
  - Indexes on the `users` collection (`email`, `role`, `is_active`, `team_id`, `created_at`)
- Data persists in the `mongo-data` Docker volume
- Dev compose exposes port 27017 to the host for tools like MongoDB Compass

### `app` — FastAPI Application

- Built from `Dockerfile` using Python 3.12 + uv
- Runs `fastapi run main.py` on port 8000
- Waits for MongoDB to be healthy before starting
- Auto-restarts on failure (`unless-stopped`)

### `seed-users` — Admin Seeder (one-shot)

- Runs `seed_users.py` once, then exits
- Creates the initial super_admin user (idempotent — safe to run multiple times)
- Waits for MongoDB to be healthy

---

## Management Script

```bash
chmod +x docker/manage.sh

# Development
./docker/manage.sh dev-up        # Start dev stack
./docker/manage.sh dev-down      # Stop dev stack
./docker/manage.sh dev-logs      # Tail dev logs
./docker/manage.sh dev-shell     # Shell into app container

# Production
./docker/manage.sh prod-up       # Start prod stack
./docker/manage.sh prod-down     # Stop prod stack
./docker/manage.sh prod-logs     # Tail prod logs

# Utilities
./docker/manage.sh build         # Rebuild all images
./docker/manage.sh clean         # Remove containers, volumes, prune
```

---

## Production Deployment

### Server Setup (Ubuntu/Debian)

```bash
# 1. Clone and enter the project
git clone <repo> && cd worknext/Backend

# 2. Create .env with production values
nano .env

# 3. Build and start
cd docker
docker compose --env-file ../.env -f docker-compose.prod.yml up -d --build

# 4. Verify
docker ps -a
docker logs worknext-app
docker logs worknext-seed
```

### Host Nginx (reverse proxy with SSL)

If you use a host-level Nginx (not the Docker `nginx.conf`), configure it to proxy to the container:

```nginx
server {
    listen 443 ssl http2;
    server_name yourdomain.com;

    ssl_certificate     /etc/letsencrypt/live/yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/yourdomain.com/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # WebSocket support
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
```

### Updating

```bash
cd ~/worknext
git pull origin main
cd Backend/docker
docker compose --env-file ../.env -f docker-compose.prod.yml up -d --build
```

---

## Troubleshooting

### MongoDB won't start
```bash
docker logs worknext-mongo
```
- Check `MONGO_ROOT_USER` and `MONGO_ROOT_PASSWORD` are set in `.env`
- If changing credentials, you must wipe the volume: `docker compose ... down -v`

### App crashes with "ServerSelectionTimeoutError"
- Check `MONGODB_URI` in `.env` does **not** contain `replicaSet=rs0`
- Check credentials in the URI match `MONGO_APP_USER` / `MONGO_APP_PASSWORD`
- Check MongoDB is healthy: `docker ps` should show `(healthy)`

### Seed fails
```bash
docker logs worknext-seed
```
- Missing `DATABASE_NAME` in `.env`
- MongoDB not ready — re-run: `docker restart worknext-seed`

### CORS errors in browser
- Config reads `CORS_ORIGINS` (not `ALLOWED_ORIGINS`)
- Add your domain: `CORS_ORIGINS=https://yourdomain.com,http://localhost:5173`

### "Connection refused" from host Nginx
- Verify the app is actually running: `docker logs worknext-app`
- Verify port mapping: `docker ps` should show `0.0.0.0:8000->8000/tcp`

### Connect to MongoDB shell
```bash
docker exec -it worknext-mongo mongosh -u <MONGO_ROOT_USER> -p <MONGO_ROOT_PASSWORD> --authenticationDatabase admin
```

> **Note**: Use `mongosh` (not `mongo`) — the `mongo` shell is not included in Mongo 6.

### Fresh start (wipe everything)
```bash
cd Backend/docker
docker compose --env-file ../.env -f docker-compose.prod.yml down -v
docker compose --env-file ../.env -f docker-compose.prod.yml up -d --build
```

---

## Security Checklist

- [ ] Strong, unique passwords for `MONGO_ROOT_PASSWORD`, `MONGO_APP_PASSWORD`, `ADMIN_PASSWORD`
- [ ] Random 256-bit `SECRET_KEY` and `JWT_SECRET_KEY` (`openssl rand -hex 32`)
- [ ] `CORS_ORIGINS` restricted to your actual domain(s)
- [ ] `.env` is in `.gitignore` and never committed
- [ ] SSL/TLS configured on host Nginx
- [ ] Firewall blocks port 27017 from external access
- [ ] `ENVIRONMENT=production` set