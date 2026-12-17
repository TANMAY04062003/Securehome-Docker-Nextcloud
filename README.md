# SecureHome — Docker + Nextcloud edition

A containerized Flask backend for the SecureHome IoT security prototype. It retains the original sensor event types, admin dashboard, arm/disarm controls, SQLite incident history, audit log, simulator, and optional SMTP alerts. It adds Nextcloud WebDAV uploads for incident JSON reports.

## Architecture

- `securehome-backend`: Flask application served by Gunicorn.
- `securehome_database`: named Docker volume holding SQLite data.
- Nextcloud: existing container, reached over its existing Docker network using WebDAV.
- `simulator.py`: runs on the host and sends events to `http://127.0.0.1:5000`.

Nextcloud is used as cloud file storage. The live SQLite database remains in a Docker volume; incident JSON copies are uploaded to Nextcloud. This avoids treating a synced file store as a live database.

## Before starting

1. Keep your existing Nextcloud container and its volumes. Do not remove them.
2. In Ubuntu/WSL, find the exact Nextcloud container and network:
   ```bash
   docker ps
   docker network ls
   ```
3. Identify the Nextcloud container name and the network it is attached to. If Nextcloud uses more than one network, use the network shared with its application container.
4. In the Nextcloud web interface, create these folders in your user's Files:
   - `SecureHome`
   - `SecureHome/Incidents`
5. In Nextcloud settings, create an **app password** for this integration. Do not use your normal account password.
6. Copy `.env.example` to `.env` and fill in all values. Never commit or share `.env`.

Example:
```bash
cp .env.example .env
nano .env
```

Set:
- `NEXTCLOUD_DOCKER_NETWORK`: exact existing Docker network name from `docker network ls`.
- `NEXTCLOUD_WEBDAV_URL`: `http://NEXTCLOUD_CONTAINER_NAME:80/remote.php/dav/files/NEXTCLOUD_USERNAME/SecureHome/Incidents/`
- `NEXTCLOUD_USERNAME`: your Nextcloud username.
- `NEXTCLOUD_APP_PASSWORD`: app password generated in Nextcloud.
- `FLASK_SECRET_KEY`, `ADMIN_PASSWORD`, and `DEVICE_API_KEY`: strong unique values.

The WebDAV hostname must be the Nextcloud container name or a network alias resolvable on that Docker network, not `localhost`. If your Nextcloud container listens on a different internal port, adjust `:80`.

Generate random secrets in Ubuntu with:
```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```
Run it separately for the Flask secret, admin password (or choose your own), and device API key.

## Start SecureHome

From this project directory:
```bash
docker compose config
docker compose up -d --build
docker compose ps
docker compose logs -f securehome-backend
```

Open:
- Dashboard: http://localhost:5000
- Health check: http://localhost:5000/health

The initial admin credentials are the values you set in `.env`.

## Test the IoT simulator

On the host machine, open another Ubuntu/PowerShell terminal in this project folder. Install the local simulator dependencies if needed:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python simulator.py
```
On Windows PowerShell, activate with `.venv\\Scripts\\Activate.ps1` instead. Choose an event from 1 to 5.

A successful event response includes `incident_created`, `email_sent`, `nextcloud_uploaded`, and `nextcloud_message`. If Nextcloud is unreachable or misconfigured, the incident is still stored locally; check the backend logs and WebDAV settings.

## Verify Nextcloud upload

Open Nextcloud Files → `SecureHome` → `Incidents`. Each incident should appear as `incident_ID.json`.

## Useful Docker commands

```bash
docker compose ps
docker compose logs -f securehome-backend
docker compose restart securehome-backend
docker compose down
```

`docker compose down` does not remove named volumes. Do not use `docker compose down -v` unless you intentionally want to delete SecureHome's persistent database volume.

## Important notes

- This is an educational prototype, not a production alarm service.
- Do not expose Flask directly to the public internet without HTTPS, CSRF protection, rate limiting, stronger device identity, and a proper deployment review.
- Keep `.env` private. Rotate any credentials that have previously been pasted into chats, source files, or repositories.
- The existing Nextcloud installation is not modified by this project. Compose attaches the SecureHome backend to the existing external Docker network; it does not recreate Nextcloud.
- This setup assumes the chosen Nextcloud Docker network is already present. If `docker compose up` reports that the external network does not exist, correct `NEXTCLOUD_DOCKER_NETWORK` in `.env` to the exact name shown by `docker network ls`.
