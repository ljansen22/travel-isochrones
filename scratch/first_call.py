"""Milestone 1: your first raw API call to OpenRouteService.

Run from anywhere in the project:
    uv run scratch/first_call.py
"""

import json
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

# 1. Load secrets from .env into environment variables, so the key never
#    appears in the code itself. Paths are built from this file's location
#    (__file__), so the script works no matter which folder you run it from.
HERE = Path(__file__).parent
load_dotenv(HERE.parent / ".env")
api_key = os.environ["ORS_API_KEY"]
lon = float(os.environ["START_LON"])
lat = float(os.environ["START_LAT"])

# 2. The endpoint: base URL + resource + profile (the travel mode).
profile = "foot-walking"
profile = "cycling-regular"  
url = f"https://api.heigit.org/openrouteservice/v2/isochrones/{profile}"

# 3. Headers: metadata about the request. ORS reads your key from
#    "Authorization"; "Content-Type" says the body we send is JSON.
headers = {
    "Authorization": api_key,
    "Content-Type": "application/json",
}

# 4. Body: what we're asking for. Note ORS wants [longitude, latitude]
#    (x, y), the reverse of what Google Maps shows you.
body = {
    "locations": [[lon, lat]],
    "range": [600, 900,1500,5000],  # seconds: 10 and 15 minutes
    "range_type": "time",
    "attributes": ["area"],  # optional extra: ask ORS to compute each zone's area
}
print(url)  # for debugging

# 5. Send it. POST because we're sending a body; timeout so it can't hang forever.
response = requests.post(url, headers=headers, json=body, timeout=30)

# 6. Inspect the response before trusting it.
print("Status code:", response.status_code)  # 200 = OK, 4xx = our fault, 5xx = theirs
print("Rate limit left today:", response.headers.get("x-ratelimit-remaining"))

if response.status_code != 200:
    print("Error body:", response.text)
    raise SystemExit(1)

data = response.json()  # turns the JSON text into Python dicts/lists

# 7. The result is GeoJSON: a "FeatureCollection" with one polygon per range.
for feature in data["features"]:
    minutes = feature["properties"]["value"] / 60
    area_km2 = feature["properties"]["area"] / 1_000_000  # ORS returns m²
    points = len(feature["geometry"]["coordinates"][0])
    print(f"{minutes:.0f} min: polygon with {points} points, area {area_km2:.2f} km²")

# 8. Save it so you can look at it on a map.
out_path = HERE / f"{profile}.geojson"
with open(out_path, "w") as f:
    json.dump(data, f)
print(f"Saved to {out_path} — drag it onto https://geojson.io to see it")
