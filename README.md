# Travel Isochrones

How far can you get from a point in 5–30 minutes on foot, by bike or by e-bike?
A small web app built to learn how to use web APIs, without any billing.

- **Backend:** Python + FastAPI. Proxies [OpenRouteService](https://openrouteservice.org)
  (isochrones + geocoding), keeps the API key secret, validates input and caches answers.
- **Frontend:** plain HTML/JS + [Leaflet](https://leafletjs.com), served by the same backend.

## Setup

Needs [uv](https://docs.astral.sh/uv/) and a free OpenRouteService key (no credit card):
<https://openrouteservice.org/dev/#/signup>

```bash
cp .env.example .env      # then put your key (and start point) in .env
uv run fastapi dev backend/main.py
```

Open <http://localhost:8000> for the map, or <http://localhost:8000/docs> to try the API.

## API

| Endpoint | What it does |
|---|---|
| `GET /api/config` | Start point from `.env` |
| `GET /api/isochrones?lon=&lat=&profile=&minutes=` | GeoJSON rings every 5 min. `profile`: `foot-walking`, `cycling-regular`, `cycling-electric` |
| `GET /api/geocode?q=&lon=&lat=` | Up to 5 places `[{label, lon, lat}]`, ranked near `lon`/`lat` if given |

Responses carry an `X-Cache: HIT/MISS` header; repeated requests don't use ORS quota.

## Project layout

```
backend/main.py     FastAPI app: ORS proxy, cache, static file serving
frontend/           index.html, app.js, style.css
scratch/            first experiments with the raw API
PLAN.md             learning milestones
```
