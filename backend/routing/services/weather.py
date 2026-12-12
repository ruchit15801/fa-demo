"""Weather fetching (Open-Meteo primary with MET Norway fallback), ETA interpolation, and 0-48h heatmap."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import math
import time
import requests
from django.core.cache import cache

from routing.risk import RISK_LABELS, evaluate_checkpoint_risk
from routing.services.routing import haversine_miles

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
MET_NORWAY_URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
MM_PER_INCH = 25.4
CM_PER_INCH = 2.54
MPS_TO_MPH = 2.23693629
USER_AGENT = "SpotterWeatherRouting/1.0 (https://github.com/ruchit15801/fa-demo)"


class WeatherError(Exception):
    pass


def _parse_iso_hour(time_str: str) -> datetime:
    normalized = time_str.replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fetch_met_norway_point(lat: float, lon: float) -> dict:
    """Fetch a single point forecast from MET Norway and normalize to Open-Meteo hourly format."""
    resp = requests.get(
        MET_NORWAY_URL,
        params={"lat": f"{lat:.4f}", "lon": f"{lon:.4f}"},
        headers={"User-Agent": USER_AGENT},
        timeout=10,
    )
    resp.raise_for_status()
    payload = resp.json()
    timeseries = payload.get("properties", {}).get("timeseries", [])

    times: list[str] = []
    winds: list[float] = []
    gusts: list[float] = []
    rains: list[float] = []
    snows: list[float] = []
    temps: list[float] = []

    for entry in timeseries:
        t_str = entry.get("time")
        if not t_str:
            continue
        data = entry.get("data", {})
        instant = data.get("instant", {}).get("details", {})
        next_1h = data.get("next_1_hours", {}).get("details", {})
        next_6h = data.get("next_6_hours", {}).get("details", {})

        wind_mps = float(instant.get("wind_speed") or 0.0)
        gust_mps = float(instant.get("wind_speed_of_gust") or (wind_mps * 1.3))
        temp_c = float(instant.get("air_temperature") or 10.0)

        if "precipitation_amount" in next_1h:
            precip_mm = float(next_1h.get("precipitation_amount") or 0.0)
        elif "precipitation_amount" in next_6h:
            precip_mm = float(next_6h.get("precipitation_amount") or 0.0) / 6.0
        else:
            precip_mm = 0.0

        # Estimate rain vs snowfall around freezing (1 cm fresh snow ~ 1 mm water equivalent)
        if temp_c <= 1.0 and precip_mm > 0:
            rain_mm = 0.0
            snow_cm = precip_mm
        else:
            rain_mm = precip_mm
            snow_cm = 0.0

        times.append(t_str.replace("Z", "+00:00"))
        winds.append(round(wind_mps * MPS_TO_MPH, 2))
        gusts.append(round(gust_mps * MPS_TO_MPH, 2))
        rains.append(round(rain_mm, 3))
        snows.append(round(snow_cm, 3))
        temps.append(round(temp_c * 9.0 / 5.0 + 32.0, 2))

    return {
        "hourly": {
            "time": times,
            "wind_speed_10m": winds,
            "wind_gusts_10m": gusts,
            "rain": rains,
            "snowfall": snows,
            "temperature_2m": temps,
        }
    }


def _fetch_open_meteo_chunk(
    chunk: list[tuple[float, float]],
    start_date: str,
    end_date: str,
) -> list[dict]:
    lat_str = ",".join(f"{lat:.4f}" for lat, _ in chunk)
    lon_str = ",".join(f"{lon:.4f}" for _, lon in chunk)

    last_status = None
    for attempt in range(2):
        resp = requests.get(
            OPEN_METEO_URL,
            params={
                "latitude": lat_str,
                "longitude": lon_str,
                "hourly": "wind_speed_10m,wind_gusts_10m,rain,snowfall,temperature_2m",
                "wind_speed_unit": "mph",
                "temperature_unit": "fahrenheit",
                "timezone": "UTC",
                "start_date": start_date,
                "end_date": end_date,
            },
            headers={"User-Agent": USER_AGENT},
            timeout=12,
        )
        last_status = resp.status_code
        if resp.ok:
            payload = resp.json()
            chunk_results = payload if isinstance(payload, list) else [payload]
            if len(chunk_results) == len(chunk):
                return chunk_results
            raise WeatherError("Unexpected weather response count from forecast provider.")

        if resp.status_code == 429 and attempt == 0:
            time.sleep(0.8)
            continue
        break

    raise WeatherError(f"Open-Meteo returned HTTP {last_status}.")


def _fetch_weather_batch(
    points: list[tuple[float, float]],
    start_date: str,
    end_date: str,
) -> list[dict]:
    """
    Fetch hourly forecast arrays for quantized coordinates with per-cell caching,
    single-request Open-Meteo batching, and MET Norway fallback on rate limits.
    """
    results: list[dict | None] = [None] * len(points)
    missing_indices: list[int] = []
    missing_points: list[tuple[float, float]] = []

    for idx, (lat, lon) in enumerate(points):
        cell_key = f"wxcell:{lat:.2f}:{lon:.2f}:{start_date}:{end_date}"
        cached = cache.get(cell_key)
        if cached is not None:
            results[idx] = cached
        else:
            missing_indices.append(idx)
            missing_points.append((lat, lon))

    if not missing_points:
        return [r for r in results if r is not None]

    # Try Open-Meteo first in chunks up to 40 points
    batch_size = 40
    fetched_missing: list[dict] = []
    open_meteo_failed = False

    for offset in range(0, len(missing_points), batch_size):
        chunk = missing_points[offset : offset + batch_size]
        try:
            chunk_data = _fetch_open_meteo_chunk(chunk, start_date, end_date)
            fetched_missing.extend(chunk_data)
        except (requests.RequestException, WeatherError):
            open_meteo_failed = True
            break

    # Fall back to MET Norway if Open-Meteo rate-limits (429) or fails
    if open_meteo_failed:
        try:
            with ThreadPoolExecutor(max_workers=8) as pool:
                fetched_missing = list(
                    pool.map(lambda pt: _fetch_met_norway_point(pt[0], pt[1]), missing_points)
                )
        except requests.RequestException as exc:
            raise WeatherError(
                "Weather forecast providers are temporarily busy. Please try again in a few seconds."
            ) from exc

    for idx, series in zip(missing_indices, fetched_missing):
        lat, lon = points[idx]
        cell_key = f"wxcell:{lat:.2f}:{lon:.2f}:{start_date}:{end_date}"
        cache.set(cell_key, series, 3600)
        results[idx] = series

    return [r for r in results if r is not None]


def _interpolate_hourly(series: dict, target_utc: datetime) -> dict[str, float]:
    """Linearly interpolate weather metrics at target_utc from hourly forecast arrays."""
    hourly = series.get("hourly", {})
    times = hourly.get("time", [])
    if not times:
        return {
            "wind_mph": 0.0,
            "wind_gusts_mph": 0.0,
            "rain_in_hr": 0.0,
            "snow_in_hr": 0.0,
            "temperature_f": 50.0,
        }

    # Support non-uniform MET Norway steps (hourly for 48h, 6-hourly later) via binary search
    parsed_times = [_parse_iso_hour(t) for t in times]
    if target_utc <= parsed_times[0]:
        idx0, idx1, frac = 0, 0, 0.0
    elif target_utc >= parsed_times[-1]:
        last = len(parsed_times) - 1
        idx0, idx1, frac = last, last, 0.0
    else:
        lo, hi = 0, len(parsed_times) - 1
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if parsed_times[mid] <= target_utc:
                lo = mid
            else:
                hi = mid
        idx0, idx1 = lo, hi
        span_sec = (parsed_times[idx1] - parsed_times[idx0]).total_seconds()
        frac = ((target_utc - parsed_times[idx0]).total_seconds() / span_sec) if span_sec > 0 else 0.0

    def interp(field: str, default: float = 0.0) -> float:
        arr = hourly.get(field, [])
        v0 = float(arr[idx0]) if idx0 < len(arr) and arr[idx0] is not None else default
        v1 = float(arr[idx1]) if idx1 < len(arr) and arr[idx1] is not None else v0
        return v0 + (v1 - v0) * frac

    return {
        "wind_mph": round(max(0.0, interp("wind_speed_10m", 0.0)), 1),
        "wind_gusts_mph": round(max(0.0, interp("wind_gusts_10m", 0.0)), 1),
        "rain_in_hr": round(max(0.0, interp("rain", 0.0) / MM_PER_INCH), 3),
        "snow_in_hr": round(max(0.0, interp("snowfall", 0.0) / CM_PER_INCH), 3),
        "temperature_f": round(interp("temperature_2m", 50.0), 1),
    }


def _deduplicate_grid_points(
    candidates: list[tuple[float, float]],
    min_spacing_miles: float = 28.0,
    max_points: int = 24,
) -> list[tuple[float, float]]:
    chosen: list[tuple[float, float]] = []
    for lat, lon in candidates:
        if len(chosen) >= max_points:
            break
        if all(haversine_miles(lat, lon, c_lat, c_lon) >= min_spacing_miles for c_lat, c_lon in chosen):
            chosen.append((round(lat, 4), round(lon, 4)))
    return chosen


def _build_corridor_grid(routes_coords: list[list[list[float]]]) -> list[tuple[float, float]]:
    """
    Sample points along each route plus lateral offsets so the 0-48h heatmap
    covers the travel corridor while staying compact for fast single-batch fetching.
    """
    candidates: list[tuple[float, float]] = []
    for coords in routes_coords:
        if len(coords) < 2:
            continue
        step = max(1, len(coords) // 10)
        sampled = coords[::step]
        if sampled[-1] != coords[-1]:
            sampled.append(coords[-1])

        for idx, pt in enumerate(sampled):
            lon, lat = float(pt[0]), float(pt[1])
            candidates.append((lat, lon))

            if idx < len(sampled) - 1 and idx % 2 == 0:
                next_lon, next_lat = float(sampled[idx + 1][0]), float(sampled[idx + 1][1])
                dx = (next_lon - lon) * max(math.cos(math.radians(lat)), 0.25)
                dy = next_lat - lat
                norm = math.hypot(dx, dy)
                if norm > 1e-6:
                    offset_deg = 0.25
                    perp_lat = (dx / norm) * offset_deg
                    perp_lon = (-dy / norm) * offset_deg / max(math.cos(math.radians(lat)), 0.25)
                    candidates.append((lat + perp_lat, lon + perp_lon))
                    candidates.append((lat - perp_lat, lon - perp_lon))

    return _deduplicate_grid_points(candidates, min_spacing_miles=28.0, max_points=24)


def enrich_routes_and_heatmap(
    route_items: list[dict],
    departure_utc: datetime,
    load_weight_lbs: float,
) -> dict:
    """
    Fetch weather for quantized route cells and corridor grid points,
    evaluate checkpoint risk at ETA, and build the 0-48h forecast heatmap payload.
    """
    max_eta_utc = departure_utc + timedelta(hours=48)
    for route in route_items:
        for cp in route["checkpoints"]:
            eta_utc = cp["eta_dt"].astimezone(timezone.utc)
            if eta_utc > max_eta_utc:
                max_eta_utc = eta_utc

    start_date = (departure_utc - timedelta(hours=1)).date().isoformat()
    end_date = (max_eta_utc + timedelta(hours=2)).date().isoformat()

    # Quantize to 0.25 deg (~17 mi) cells to stay well within Open-Meteo rate limits
    point_index: dict[tuple[float, float], int] = {}
    unique_points: list[tuple[float, float]] = []

    def register_point(lat: float, lon: float) -> int:
        q_lat = round(lat * 4.0) / 4.0
        q_lon = round(lon * 4.0) / 4.0
        key = (q_lat, q_lon)
        if key not in point_index:
            point_index[key] = len(unique_points)
            unique_points.append((round(q_lat, 4), round(q_lon, 4)))
        return point_index[key]

    cp_point_indices: list[list[int]] = []
    for route in route_items:
        indices = [register_point(cp["lat"], cp["lon"]) for cp in route["checkpoints"]]
        cp_point_indices.append(indices)

    corridor_points = _build_corridor_grid(
        [route["geometry"]["coordinates"] for route in route_items]
    )
    corridor_indices = [register_point(lat, lon) for lat, lon in corridor_points]

    weather_series = _fetch_weather_batch(unique_points, start_date, end_date)

    # Enrich each route's checkpoints at their exact ETA
    for r_idx, route in enumerate(route_items):
        for c_idx, cp in enumerate(route["checkpoints"]):
            series = weather_series[cp_point_indices[r_idx][c_idx]]
            eta_utc = cp["eta_dt"].astimezone(timezone.utc)
            wx = _interpolate_hourly(series, eta_utc)
            risk = evaluate_checkpoint_risk(
                wind_mph=wx["wind_mph"],
                rain_in_hr=wx["rain_in_hr"],
                snow_in_hr=wx["snow_in_hr"],
                load_weight_lbs=load_weight_lbs,
            )
            cp.pop("eta_dt", None)
            cp.update(
                {
                    **wx,
                    "base_risk_level": risk.base_level,
                    "risk_level": risk.level,
                    "risk_label": RISK_LABELS[risk.level],
                    "risk_score": risk.score,
                    "wind_level": risk.wind_level,
                    "rain_level": risk.rain_level,
                    "snow_level": risk.snow_level,
                    "load_rule_applied": risk.load_rule_applied,
                }
            )

    # Build 0-48h hourly corridor heatmap data
    timestamps = [
        (departure_utc + timedelta(hours=h)).isoformat() for h in range(49)
    ]
    heatmap_points = []
    for point_idx, (lat, lon) in zip(corridor_indices, corridor_points):
        series = weather_series[point_idx]
        hourly_frames = []
        for h in range(49):
            t_utc = departure_utc + timedelta(hours=h)
            wx = _interpolate_hourly(series, t_utc)
            risk = evaluate_checkpoint_risk(
                wind_mph=wx["wind_mph"],
                rain_in_hr=wx["rain_in_hr"],
                snow_in_hr=wx["snow_in_hr"],
                load_weight_lbs=load_weight_lbs,
            )
            hourly_frames.append(
                [risk.score, wx["wind_mph"], wx["rain_in_hr"], wx["snow_in_hr"]]
            )
        heatmap_points.append({"lat": lat, "lon": lon, "hourly": hourly_frames})

    return {
        "timestamps": timestamps,
        "points": heatmap_points,
    }
