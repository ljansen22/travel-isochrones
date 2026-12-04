"""Backend: proxies OpenRouteService and serves the map frontend.

Run from the project root:
    uv run fastapi dev backend/main.py
Then open http://localhost:8000 for the map, or /docs to try the endpoints.
"""

import os
from enum import Enum
from pathlib import Path

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.staticfiles import StaticFiles

PROJECT_DIR = Path(__file__).parent.parent
load_dotenv(PROJECT_DIR / ".env")
ORS_API_KEY = os.environ["ORS_API_KEY"]
START_LON = float(os.environ["START_LON"])
START_LAT = float(os.environ["START_LAT"])
ORS_BASE_URL = "https://api.heigit.org/openrouteservice/v2"
PELIAS_URL = "https://api.heigit.org/pelias/v1/search"  # ORS geocoding


class Profile(str, Enum):
    """The travel modes we allow. FastAPI rejects anything else with a 422."""

    walking = "foot-walking"
    cycling = "cycling-regular"
    ebike = "cycling-electric"


# Remembered ORS answers, so asking the same thing twice costs no quota.
# A plain dict in memory: fast and simple, but emptied when the server
# restarts. Dicts keep insertion order, so the first key is the oldest.
CACHE_MAX_ITEMS = 500
_cache: dict[tuple, object] = {}


def cache_get(key: tuple, response: Response):
    """Return the cached value for key, or None. Marks the response HIT or MISS."""
    hit = key in _cache
    # A custom header: look for "x-cache" in the browser's Network tab.
    response.headers["X-Cache"] = "HIT" if hit else "MISS"
    return _cache.get(key)


def cache_set(key: tuple, value):
    if len(_cache) >= CACHE_MAX_ITEMS:
        _cache.pop(next(iter(_cache)))  # full: forget the oldest entry
    _cache[key] = value


app = FastAPI(title="Travel Isochrones")


@app.get("/api/config")
def get_config():
    """Tell the frontend where to center the map (from .env, so it stays private)."""
    return {"start": {"lon": START_LON, "lat": START_LAT}}


def call_ors(method: str, url: str, **kwargs) -> dict:
    """Send a request to OpenRouteService with our key; turn failures into HTTP errors.

    Shared by every endpoint, so the error handling lives in one place.
    """
    try:
        response = requests.request(
            method, url, headers={"Authorization": ORS_API_KEY}, timeout=30, **kwargs
        )
    except requests.RequestException as error:
        # Couldn't reach ORS at all (no internet, DNS failure, timeout...).
        raise HTTPException(504, f"Could not reach OpenRouteService: {error}")

    if response.status_code == 429:
        raise HTTPException(429, "OpenRouteService rate limit reached, try again later")
    if response.status_code != 200:
        # Isochrone errors look like {"error": {"message": ...}},
        # geocoding errors like {"geocoding": {"errors": [...]}}.
        try:
            data = response.json()
            message = data["error"]["message"] if "error" in data else data["geocoding"]["errors"][0]
        except (ValueError, KeyError, TypeError, IndexError):
            message = response.text[:200]
        # 502 Bad Gateway = "the server I depend on gave me a bad answer".
        raise HTTPException(502, f"OpenRouteService error {response.status_code}: {message}")

    return response.json()


@app.get("/api/isochrones")
def get_isochrones(
    response: Response,
    lon: float = Query(ge=-180, le=180, description="Longitude, e.g. 5.1101"),
    lat: float = Query(ge=-90, le=90, description="Latitude, e.g. 52.0894"),
    profile: Profile = Profile.walking,
    minutes: int = Query(30, ge=5, le=45, description="Largest ring, in minutes"),
):
    """Return GeoJSON rings every 5 minutes, up to `minutes`, around a point."""
    # Round to 4 decimals (~10 m), so two clicks a few meters apart share
    # one cache entry. 10 m makes no visible difference to a 30-minute zone.
    lon, lat = round(lon, 4), round(lat, 4)
    key = ("isochrones", profile.value, lon, lat, minutes)
    if cached := cache_get(key, response):
        return cached

    body = {
        "locations": [[lon, lat]],
        "range": [minutes * 60],
        "interval": 5 * 60,
        "range_type": "time",
        "attributes": ["area"],
    }
    data = call_ors("POST", f"{ORS_BASE_URL}/isochrones/{profile.value}", json=body)
    cache_set(key, data)  # only reached on success: errors are never cached
    return data


@app.get("/api/geocode")
def geocode(
    response: Response,
    q: str = Query(min_length=2, max_length=200, description="Address or place, e.g. Domtoren Utrecht"),
    lon: float | None = Query(None, ge=-180, le=180, description="Prefer results near this point"),
    lat: float | None = Query(None, ge=-90, le=90),
):
    """Turn text into a short list of candidate places: [{label, lon, lat}, ...]."""
    params = {"text": q.strip(), "size": 5}
    if lon is not None and lat is not None:
        # Only a preference: nearby results rank higher, far ones still appear.
        # Rounded to ~1 km, so searching again after panning a bit still hits the cache.
        params["focus.point.lon"] = round(lon, 2)
        params["focus.point.lat"] = round(lat, 2)
    key = ("geocode", q.strip().lower(), params.get("focus.point.lon"), params.get("focus.point.lat"))
    if (cached := cache_get(key, response)) is not None:
        return cached

    data = call_ors("GET", PELIAS_URL, params=params)

    # ORS sends ~25 fields per result; the frontend only needs three.
    places = [
        {
            "label": feature["properties"]["label"],
            "lon": feature["geometry"]["coordinates"][0],
            "lat": feature["geometry"]["coordinates"][1],
        }
        for feature in data["features"]
    ]
    cache_set(key, places)
    return places


# Serve frontend/ (index.html, app.js, style.css) at http://localhost:8000/.
# This must come after the /api routes: mounted at "/", it would otherwise
# catch every request before they get a chance.
app.mount("/", StaticFiles(directory=PROJECT_DIR / "frontend", html=True), name="frontend")
