# 6 Minute Loom Walkthrough Script

Target length: 6 to 8 minutes.
Setup before hitting Record:
- Start the app locally (or open your deployed Render URL in Chrome).
- Have `backend/routing/risk.py`, `backend/routing/services/routing.py`, `backend/routing/services/weather.py`, and `frontend/src/components/RouteMap.tsx` open in VS Code tabs so you can switch cleanly without searching for files.

---

## Part 1: Live app demo (0:00 to 3:00)

### Screen: Browser showing the app at startup
Say:
"Hi, this is my submission for the Spotter Full Stack Developer assessment. It is a React and Django web app that helps truck drivers pick the safest route based on forecast weather at each checkpoint's arrival time, load weight, and travel duration."

### Action: Click the "Denver" preset, keep 44,000 lb, choose 25 mi, click "Find Safest Route"
Say:
"Let's run a trip from Denver, Colorado to Salt Lake City, Utah with a 44,000 pound load, sampling weather every 25 miles. Notice that 44,000 pounds is above the 40,000 pound threshold, so any checkpoint with 35 to 44 mph winds will upgrade from High to Severe."

### Screen: Routes and map loaded
Say:
"The backend queried OSRM for three distinct driving routes, calculated the truck's estimated arrival time at every 25 mile marker, and pulled hourly forecasts from Open-Meteo for each checkpoint. On the left, Option 1 is marked Recommended with the exact reason why it won, following the priority order from the spec: fewest No Travel miles, then Severe miles, High miles, lowest average risk, and shortest travel time."

### Action: Click the second route card, then switch to the "Checkpoints" tab and click a checkpoint row
Say:
"Clicking any route card or clicking a dashed alternate route directly on the map focuses that option. Switching to the Checkpoints tab shows every mile marker with its ETA, wind speed, rain rate, snow rate, and risk badge. Clicking a checkpoint pans the map there and opens the detail popup. If a load rule triggered on a segment, you see that explanation right on the checkpoint."

### Action: Drag the 0 to 48 hour slider and press Play
Say:
"At the bottom of the map is the 0 to 48 hour corridor weather heatmap. The backend sends a pre-scored 48 hour grid across the travel corridor in the initial response, so dragging this slider or hitting Play updates the WebGL heatmap in MapLibre without extra API calls. You can also switch between combined Risk, Wind, and Rain/Snow views."

### Action: Change Sample Interval to 10 mi (or Load Weight to 20,000 lb) and re-run briefly
Say:
"If we switch the sampling interval to 10 miles or drop the load weight to 20,000 pounds, the checkpoint density and load-adjusted risk scores update right away."

---

## Part 2: Architecture and backend logic (3:00 to 5:30)

### Screen: VS Code -> `backend/routing/risk.py`
Say:
"Looking at the backend, `risk.py` holds the pure risk and ranking logic. `classify_wind`, `classify_rain`, and `classify_snow` implement the exact thresholds from the spec. Then `evaluate_checkpoint_risk` applies the three load weight overrides on top of the base weather level. `summarize_route_risk` computes distance-weighted average risk and mileage per bucket so partial segments at the end of a trip do not skew the average. `route_sort_key` orders routes by No Travel miles first, then Severe miles, High miles, average risk, and travel duration."

### Screen: VS Code -> `backend/routing/services/routing.py`
Say:
"In `routing.py`, `fetch_three_routes` requests alternatives from OSRM. Since OSRM sometimes returns only one or two alternatives on long highway corridors, the function probes perpendicular corridor waypoints and deduplicates geometries until it finds three genuinely distinct routes. `sample_route_checkpoints` walks OSRM's turn-by-turn step durations rather than assuming one constant speed for the whole trip, so interstate segments advance faster than urban segments."

### Screen: VS Code -> `backend/routing/services/weather.py`
Say:
"In `weather.py`, we deduplicate nearby coordinates and batch-fetch hourly forecasts from Open-Meteo in groups of 50. Two quick implementation details worth noting: Open-Meteo returns rain in millimeters and snowfall in centimeters by default, so we convert both explicitly to inches per hour. And instead of snapping to the nearest whole hour, `_interpolate_hourly` linearly interpolates between the two bracketing forecast hours at each checkpoint's exact ETA."

---

## Part 3: Frontend performance and tests (5:30 to 6:45)

### Screen: VS Code -> `frontend/src/components/RouteMap.tsx`
Say:
"On the frontend, `RouteMap.tsx` uses MapLibre GL JS rather than DOM markers so route lines, clickable checkpoints, and the heatmap layer all render on WebGL. When you scrub the 0 to 48 hour slider, React only updates the GeoJSON data on the existing `corridor-heatmap` source, keeping animation smooth."

### Screen: Terminal running `python manage.py test`
Say:
"Finally, I added unit and API tests in `backend/routing/tests.py` covering every wind, rain, and snow boundary value, load weight upgrades, 10, 25, and 50 mile interval mileage preservation, and the ranking tie-breakers. Thanks for watching."
