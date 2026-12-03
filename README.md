# UptimeWatch

A local-first HTTP endpoint monitoring dashboard built with Python, FastAPI and SQLite. Add public URLs, run manual health checks, inspect response codes and latency, and view historical success rates.

## Features

- Add and delete monitored services; duplicate URL validation
- Manual HTTP checks with a five-second HTTP client timeout and no redirect following
- Persistent check history and latest status
- Successful-check percentage (not continuous time-based availability)
- Responsive vanilla JavaScript dashboard and OpenAPI documentation
- Dockerfile and GitHub Actions test workflow

## Quick start

Python 3.11+ recommended.

```sh
python -m venv .venv
# macOS/Linux:
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000 and add `https://example.com/`. Click **Check now**. Swagger UI: http://127.0.0.1:8000/docs.

```sh
python -m pytest -q
```

## Docker

```sh
docker build -t uptimewatch .
docker run --rm -p 127.0.0.1:8000:8000 -v uptimewatch-data:/data uptimewatch
```

## Architecture

Browser → FastAPI → SQLite. The check endpoint also uses HTTPX to probe the target service. A monitor owns many checks; deleting the monitor cascades to its checks. HTTP 2xx and 3xx count as successful checks; redirects are not followed.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/monitors` | List monitors and latest results |
| POST | `/api/monitors` | Add monitor |
| POST | `/api/monitors/{id}/check` | Run and persist check |
| GET | `/api/monitors/{id}/checks` | Last 100 checks |
| DELETE | `/api/monitors/{id}` | Delete monitor and history |

## Limitations and roadmap

This is a single-user local demo, not a hosted monitoring service. No authentication, scheduler, alerts, or rate limiting yet. Public-address validation blocks obvious private targets, but DNS re-resolution is not pinned and the code is not a complete SSRF defense. Do not expose this app to untrusted users or networks. Future work: scheduled checks, alert notifications, stronger network isolation, authentication, and browser tests.

## Learning goals

REST API design, asynchronous network I/O, relational data modeling, error handling, automated API tests, container packaging, and continuous integration.
