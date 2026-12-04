// Click the map → ask our backend for each travel mode → draw one outline per mode.

const MAX_MINUTES = 30;

// The travel modes, keyed by their ORS profile name. The panel's checkboxes
// are generated from this list, so adding a mode only means adding a line.
const MODES = {
  "foot-walking": { label: "Walk", color: "#1b9e77" },
  "cycling-regular": { label: "Bike", color: "#7570b3" },
  "cycling-electric": { label: "E-bike", color: "#d95f02" },
};

// Everything the page "knows". The map is always drawn from this.
const state = {
  origin: null, // { lon, lat }
  minutes: 15, // which ring the slider selects
  enabled: new Set(Object.keys(MODES)), // which modes are ticked
  results: {}, // profile → GeoJSON with all rings, for the current origin
};

// Goes up every time the origin changes, so slow answers for an old
// origin can be recognised and thrown away (see loadModes).
let originVersion = 0;

const statusEl = document.getElementById("status");
const minutesInput = document.getElementById("minutes");
const minutesOut = document.getElementById("minutes-out");

// 1. The map. Tiles (the map images) come from OpenStreetMap, which asks
//    that you credit them, hence the attribution.
const map = L.map("map");
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);

const marker = L.marker([0, 0]);
const outlines = L.featureGroup().addTo(map); // all drawn shapes, cleared on redraw

buildModeControls();
setupSearch();
start();

async function start() {
  // 2. A GET to our own backend. No host in the URL means "the same server
  //    this page came from", i.e. localhost:8000.
  let config;
  try {
    config = await getJson("/api/config");
  } catch (error) {
    // The page itself loaded, so this usually means the server has stopped since.
    setStatus(`Can't reach the backend — is the server running? (${error.message})`, "error");
    return;
  }
  const { lon, lat } = config.start;

  map.setView([lat, lon], 13);
  map.on("click", (event) => setOrigin(event.latlng.lng, event.latlng.lat));

  minutesInput.addEventListener("input", () => {
    state.minutes = Number(minutesInput.value);
    minutesOut.textContent = `${state.minutes} min`;
    draw(); // only redraws: all rings are already downloaded, no API call
  });

  await setOrigin(lon, lat);
  if (outlines.getLayers().length) map.fitBounds(outlines.getBounds());
}

function buildModeControls() {
  const container = document.getElementById("modes");
  for (const [profile, mode] of Object.entries(MODES)) {
    const row = document.createElement("label");
    row.className = "mode";
    row.innerHTML = `
      <input type="checkbox" checked>
      <span class="swatch" style="background:${mode.color}"></span>
      ${mode.label}
      <span class="area" id="area-${profile}"></span>`;

    row.querySelector("input").addEventListener("change", (event) => {
      if (event.target.checked) {
        state.enabled.add(profile);
        // Only call the API if we don't have this mode for this origin yet.
        if (!state.results[profile]) loadModes([profile]);
      } else {
        state.enabled.delete(profile);
      }
      draw();
    });
    container.appendChild(row);
  }
}

function setupSearch() {
  const form = document.getElementById("search");
  const input = document.getElementById("search-input");
  const list = document.getElementById("search-results");
  const button = form.querySelector("button");

  form.addEventListener("submit", async (event) => {
    event.preventDefault(); // stop the browser's default: reloading the page
    list.replaceChildren();
    setStatus("Searching…", "busy");
    button.disabled = true; // no double submits while we wait

    try {
      // Send the map center too, so nearby places rank first.
      const center = map.getCenter();
      const params = new URLSearchParams({ q: input.value, lon: center.lng, lat: center.lat });
      const places = await getJson(`/api/geocode?${params}`);
      setStatus("");
      showSearchResults(list, places);
    } catch (error) {
      setStatus(`Search failed — ${error.message}`, "error");
    } finally {
      // finally runs whether it worked or not, so the button always comes back.
      button.disabled = false;
    }
  });
}

function showSearchResults(list, places) {
  if (places.length === 0) {
    const empty = document.createElement("li");
    empty.className = "empty";
    empty.textContent = "No places found. Try the local name, or add the city.";
    list.append(empty);
    return;
  }

  for (const place of places) {
    const button = document.createElement("button");
    // textContent, not innerHTML: labels come from an outside API, and
    // innerHTML would run any HTML/script hidden in them.
    button.textContent = place.label;
    button.addEventListener("click", async () => {
      list.replaceChildren();
      map.setView([place.lat, place.lon], 13);
      await setOrigin(place.lon, place.lat);
      if (outlines.getLayers().length) map.fitBounds(outlines.getBounds());
    });

    const item = document.createElement("li");
    item.append(button);
    list.append(item);
  }
}

async function setOrigin(lon, lat) {
  state.origin = { lon, lat };
  state.results = {};
  originVersion++;
  marker.setLatLng([lat, lon]).addTo(map);
  draw();
  await loadModes([...state.enabled]);
}

async function loadModes(profiles) {
  const version = originVersion;
  const { lon, lat } = state.origin;
  setStatus("Calculating…", "busy");

  // 3. Start all requests at once and wait until every one has finished.
  //    allSettled (unlike Promise.all) doesn't give up when one fails, so a
  //    failing mode doesn't stop the others from being drawn.
  const outcomes = await Promise.allSettled(profiles.map((p) => fetchIsochrones(lon, lat, p)));

  // 4. While we waited, the user may have clicked somewhere else. Then
  //    these answers are for the old spot: drop them.
  if (version !== originVersion) return;

  const errors = [];
  outcomes.forEach((outcome, i) => {
    const profile = profiles[i];
    if (outcome.status === "fulfilled") {
      state.results[profile] = outcome.value;
    } else {
      errors.push(`${MODES[profile].label}: ${outcome.reason.message}`);
    }
  });

  draw();
  setStatus(errors.join("\n"), errors.length > 0 ? "error" : "");
}

function fetchIsochrones(lon, lat, profile) {
  const params = new URLSearchParams({ lon, lat, profile, minutes: MAX_MINUTES });
  return getJson(`/api/isochrones?${params}`);
}

// GET a URL from our backend and return the parsed JSON, or throw an Error
// with the backend's message. Every API call in this file goes through here.
async function getJson(url) {
  const response = await fetch(url);
  const data = await response.json();

  // fetch() does NOT throw on 4xx/5xx, so check it ourselves, just like
  // status_code in Python. FastAPI puts the reason in "detail".
  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    throw new Error(`${response.status} ${detail}`);
  }
  return data;
}

function draw() {
  outlines.clearLayers();

  const shown = [];
  for (const [profile, mode] of Object.entries(MODES)) {
    const ring = state.enabled.has(profile) ? findRing(state.results[profile], state.minutes) : null;
    document.getElementById(`area-${profile}`).textContent = ring
      ? `${(ring.properties.area / 1e6).toFixed(1)} km²`
      : "";
    if (ring) shown.push({ ring, mode });
  }

  // Biggest area first, so the smaller shapes end up on top and stay clickable/visible.
  shown.sort((a, b) => b.ring.properties.area - a.ring.properties.area);
  for (const { ring, mode } of shown) {
    L.geoJSON(ring, { style: { color: mode.color, weight: 2, fillOpacity: 0.15 } }).addTo(outlines);
  }
}

// ORS returns one feature per ring; "value" is its time in seconds.
function findRing(geojson, minutes) {
  return geojson?.features.find((f) => f.properties.value === minutes * 60);
}

// kind: "" for plain text, "busy" to show a spinner, "error" for red text.
function setStatus(text, kind = "") {
  statusEl.textContent = text;
  statusEl.className = kind;
}
