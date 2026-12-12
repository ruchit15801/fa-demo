# Spotter Weather-Aware Truck Routing

A React and Django web application that compares three driving routes for a commercial truck trip, samples weather at each checkpoint's estimated arrival time, applies wind and load weight limits, and displays a 0 to 48 hour weather risk heatmap across the travel corridor.

## What the app does

Given an origin, destination, departure date and time, load weight in pounds, and checkpoint sampling interval (10, 25, or 50 miles), the backend:

1. Resolves origin and destination coordinates through Photon with a Nominatim fallback.
2. Fetches three distinct driving routes from OSRM. When OSRM returns fewer than three alternatives, the service probes perpendicular corridor waypoints so drivers still get three road-snapped options.
3. Walks each route's turn-by-turn steps to estimate speed-adjusted arrival times at every 10, 25, or 50 mile checkpoint.
4. Batches checkpoint and corridor coordinates to Open-Meteo and linearly interpolates hourly wind speed, wind gusts, rain, snowfall, and temperature at each checkpoint's ETA.
5. Scores each checkpoint against the weather and load rules, computes distance-weighted exposure, and recommends the safest route.

## Risk and load rules

Checkpoint thresholds:

| Condition | Low | Moderate | High | Severe | No Travel |
| --- | --- | --- | --- | --- | --- |
| Wind (mph) | Under 25 | 25 to 34 | 35 to 44 | 45 to 54 | 55 or higher |
| Rain (in/hr) | Under 0.10 | 0.10 to 0.25 | 0.25 to 0.50 | 0.50 to 1.00 | Over 1.00 |
| Snow (in/hr) | Under 0.5 | 0.5 to 1.0 | 1.0 to 2.0 | 2.0 to 3.0 | Over 3.0 |

Load rules:

- Wind at or above 55 mph is No Travel for any load.
- Wind from 45 to 54 mph with a load over 30,000 lb upgrades risk to No Travel.
- Wind from 35 to 44 mph with a load over 40,000 lb upgrades risk to Severe.

Route ranking order:

1. Avoid No Travel miles
2. Fewest Severe miles
3. Fewest High miles
4. Lowest distance-weighted average risk
5. Shortest travel time

## Project layout

- `backend/routing/risk.py`: Weather threshold classification, load weight overrides, route summaries, and ranking logic.
- `backend/routing/services/geocoding.py`: Place autocomplete and coordinate resolution.
- `backend/routing/services/routing.py`: Three-route OSRM fetching and ETA checkpoint interpolation.
- `backend/routing/services/weather.py`: Open-Meteo batch fetching, ETA weather interpolation, and 48 hour corridor heatmap grid generation.
- `backend/routing/tests.py`: Unit and API tests covering thresholds, load rules, sampling intervals, and route ranking.
- `frontend/src/components/RouteMap.tsx`: MapLibre GL map with route overlays, checkpoint popups, and WebGL 0 to 48 hour forecast heatmap slider.

## Local development

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
python manage.py test
python manage.py runserver 8000
```

### 2. Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` requests to `http://127.0.0.1:8000`.

### Single-server production test locally

```bash
cd frontend
npm run build
cd ../backend
python manage.py collectstatic --noinput
python manage.py runserver 8000
```

Open `http://127.0.0.1:8000` to verify Django serving the compiled React app through WhiteNoise.

## Free hosting (Koyeb or Render)

No external API keys are required because geocoding (Photon/Nominatim), routing (OSRM), weather (Open-Meteo), and map tiles (OpenFreeMap with Esri fallback) all use free public endpoints.

### Option A: Koyeb (Free Nano Web Service via Dockerfile)

1. Push this repository to GitHub.
2. In Koyeb, select **Create Web Service > GitHub** and pick your repository.
3. Choose the **Free** instance, set **Builder** to **Dockerfile**, and set the port to `8000`.
4. Add these environment variables:
   - `DJANGO_DEBUG=false`
   - `DJANGO_SECRET_KEY=<any long random string>`
   - `DJANGO_ALLOWED_HOSTS=.koyeb.app,localhost,127.0.0.1`
5. Deploy to get your live `https://<app-name>.koyeb.app` URL.

### Option B: Render (Free Blueprint)

1. Push this repository to GitHub.
2. Log in to Render and choose **New > Blueprint** (or **New > Web Service**).
3. Connect your GitHub repository. Render reads `render.yaml` automatically and configures the free plan using `./build.sh` and `gunicorn`.
4. Once the build finishes, open your `https://<service-name>.onrender.com` URL.

Note on Render's free tier: free web services spin down after 15 minutes without traffic, so the first request after an idle period can take 30 to 50 seconds to wake up.

## API endpoints

- `GET /api/health/`: Service health check.
- `GET /api/geocode/?q=Denver`: Location search suggestions.
- `POST /api/routes/analyze/`: Evaluates three routes, checkpoints, recommendation, and 48 hour heatmap data.
