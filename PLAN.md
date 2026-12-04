# Travel Isochrones — Project Plan

**Goal:** learn how to use web APIs by building a small web app that shows how far
you can get from a point in 5 / 10 / 15 / 30 minutes on foot, by bike and by e-bike.

**Constraint:** no billing. We use [OpenRouteService](https://openrouteservice.org)
(ORS): free key, no credit card. The free plan has daily and per-minute request
limits; check your dashboard for the current numbers.

> Base URL: `https://api.heigit.org/openrouteservice/v2/...` (the old `api.openrouteservice.org` was shut down on 2026-11-24).

## Architecture

```
Browser (frontend/)                 Python backend (backend/)            OpenRouteService
┌──────────────────────┐   fetch    ┌────────────────────────┐  HTTPS   ┌──────────────┐
│ index.html + Leaflet │ ─────────► │ FastAPI                │ ───────► │ /isochrones  │
│ click map / search   │ ◄───────── │ holds ORS_API_KEY (.env)│ ◄─────── │ /geocode     │
│ draw colored zones   │  GeoJSON   │ validates + caches     │  GeoJSON └──────────────┘
└──────────────────────┘            └────────────────────────┘
```

Why a backend? If the browser called ORS directly, anyone could read your API key
in the page source. The backend is a small **proxy** that keeps the key secret.

## Decisions

| Topic       | Choice                                                    |
|-------------|-----------------------------------------------------------|
| API         | OpenRouteService (isochrones + geocoding)                 |
| Backend     | Python + FastAPI (auto-generated `/docs` page to test endpoints) |
| Frontend    | Plain HTML/JS + Leaflet (no build tools)                  |
| Location    | Sample point (Utrecht Centraal) in `.env`; swap in your home later |
| Modes       | `foot-walking`, `cycling-regular`, `cycling-electric`     |
| Time rings  | 5, 10, 15, 30 min                                          |
| Secrets     | `.env` (git-ignored), template in `.env.example`          |

## Milestones

Each step ends with something you can run and check yourself.

- [x] **0. Get a key.** Sign up at ORS, put the key in `.env`.
- [x] **1. First raw API call.** `scratch/first_call.py` uses `requests` to POST
      to `/v2/isochrones/foot-walking`. Learn: endpoints, HTTP methods, headers,
      JSON body, status codes. Save the response and look at it on geojson.io.
- [x] **2. Explore the API.** Try different profiles, `range` values,
      `range_type` (time vs. distance) and `interval`. Trigger errors on purpose
      (bad key → 403, too many requests → 429) and read the error responses.
      Learn: API docs, parameters, rate limits.
- [x] **3. Backend endpoint.** FastAPI `GET /api/isochrones?lon=&lat=&profile=`
      that calls ORS and returns the GeoJSON. Test it at `localhost:8000/docs`.
      Learn: building your own API, environment variables, error handling.
- [x] **4. Map frontend.** Leaflet map; clicking calls your backend and draws the
      time rings in a color gradient with a legend.
      Learn: `fetch()`, async JS, GeoJSON on a map.
- [x] **5. Modes.** Walk / bike / e-bike checkboxes + time slider. One request per mode per click
      (all rings at once), fetched in parallel; the slider only redraws.
      Learn: `Promise.allSettled`, client-side state, ignoring stale responses.
- [x] **6. Address search.** Backend `GET /api/geocode?q=` → ORS geocoding →
      move map + recompute.
- [x] **7. Polish.** In-memory cache in the backend (coordinates rounded to ~10 m,
      `X-Cache: HIT/MISS` header, errors never cached), spinner, disabled search
      button while waiting, clear error when the backend is down, phone layout, README.
      Learn: caching trade-offs, `try/finally`, CSS media queries.
- [ ] **Your turn:** put your home location in `.env` (`START_LON` / `START_LAT`).

## Ideas for later

- Click a mode's area to see "you can reach X km² in Y min" as a popup.
- Store the cache on disk (e.g. SQLite) so it survives server restarts.
- Compare with a second API (Valhalla's public server) behind the same `/api/isochrones`.
- Deploy it (e.g. a free hosting tier) with the key as an environment variable.

## Folder layout

```
travel-isochrones/
├── README.md        ← how to run it
├── PLAN.md          ← this file
├── .env.example     ← template (committed)
├── .env             ← your key + location (NOT committed)
├── pyproject.toml   ← dependencies, managed by uv (`uv add <pkg>`, `uv run <script>`)
├── scratch/         ← exploration scripts (milestones 1–2)
├── backend/         ← FastAPI app (milestone 3+)
└── frontend/        ← index.html, app.js, style.css (milestone 4+)
```
