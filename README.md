# UptimeWatch

[![CI](https://github.com/kaanbrs46/uptimewatch/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/kaanbrs46/uptimewatch/actions/workflows/ci.yml)

[English introduction](INTRO.en.md) · [Türkçe tanıtım](INTRO.tr.md)

Monitor public HTTP endpoints with scheduled and manual checks, latency charts, and in-app alerts.

## Screenshot

![UptimeWatch monitoring dashboard](docs/screenshot.png)

## Architecture

```mermaid
flowchart LR
    Browser[Monitoring dashboard] --> API[FastAPI]
    Scheduler[Periodic scheduler] --> Probe[Public IP probe]
    API --> Probe
    Probe --> Endpoint[Public HTTP endpoint]
    Probe --> DB[(SQLite history and alerts)]
    API --> DB
```

## Run locally

With Python 3.12, create and activate a virtual environment, then run `pip install -r requirements-dev.txt` and `python -m uvicorn app.main:app --port 8000`. Open http://127.0.0.1:8000 and add a public HTTP(S) endpoint. The default check interval is 300 seconds. Set `UPTIME_INTERVAL_SECONDS` to change it, with a minimum of 30 seconds.

For Docker, run `docker build -t uptimewatch .` and `docker run --rm -p 127.0.0.1:8000:8000 -v uptimewatch-data:/data uptimewatch`.

## Design notes

A single FastAPI worker runs the scheduler. SQLite stores monitors, responses, latency, and alert acknowledgments. Alerts appear in the app when a monitor goes down or recovers and require no outbound notification credentials.

The probe validates every DNS answer, connects directly to a validated public IP, preserves the original TLS name, and disables redirects and proxies. The dashboard binds to loopback for trusted local use. The success percentage is based on recorded checks.

## Tests

Run `python -m pytest -q` for monitor CRUD, check history, scheduling, alert transitions, address filtering, and the validated connection path.

## License

[MIT](LICENSE)
