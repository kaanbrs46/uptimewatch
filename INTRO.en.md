# UptimeWatch

UptimeWatch is a local dashboard for checking public HTTP and HTTPS endpoints periodically or on demand. It shows each service’s latest response and its check history in one place.

## What you can do

- Add an endpoint and run a check whenever needed.
- View the latest status, HTTP response code, and response time.
- Review past checks and the percentage that succeeded.

## How it works

FastAPI receives check requests, HTTPX contacts the endpoint, and SQLite stores the results. The dashboard charts response times and shows in-app alerts when a service goes down or recovers.

See the [README](README.md) for setup and testing instructions.
