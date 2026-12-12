"""Weather risk classification, load rules, and route ranking logic."""

from dataclasses import dataclass
from typing import Any

RISK_LEVELS = ("low", "moderate", "high", "severe", "no_travel")

RISK_LABELS = {
    "low": "Low",
    "moderate": "Moderate",
    "high": "High",
    "severe": "Severe",
    "no_travel": "No Travel",
}

RISK_SCORES = {
    "low": 0,
    "moderate": 1,
    "high": 2,
    "severe": 3,
    "no_travel": 4,
}


@dataclass(frozen=True)
class CheckpointRisk:
    base_level: str
    level: str
    score: int
    wind_level: str
    rain_level: str
    snow_level: str
    load_rule_applied: str | None


def classify_wind(wind_mph: float) -> str:
    if wind_mph >= 55.0:
        return "no_travel"
    if wind_mph >= 45.0:
        return "severe"
    if wind_mph >= 35.0:
        return "high"
    if wind_mph >= 25.0:
        return "moderate"
    return "low"


def classify_rain(rain_in_hr: float) -> str:
    if rain_in_hr > 1.00:
        return "no_travel"
    if rain_in_hr >= 0.50:
        return "severe"
    if rain_in_hr >= 0.25:
        return "high"
    if rain_in_hr >= 0.10:
        return "moderate"
    return "low"


def classify_snow(snow_in_hr: float) -> str:
    if snow_in_hr > 3.0:
        return "no_travel"
    if snow_in_hr >= 2.0:
        return "severe"
    if snow_in_hr >= 1.0:
        return "high"
    if snow_in_hr >= 0.5:
        return "moderate"
    return "low"


def _max_risk_level(*levels: str) -> str:
    best = "low"
    best_score = 0
    for level in levels:
        score = RISK_SCORES[level]
        if score > best_score:
            best_score = score
            best = level
    return best


def evaluate_checkpoint_risk(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_weight_lbs: float,
) -> CheckpointRisk:
    """Classify checkpoint risk from weather metrics and truck load weight."""
    wind_level = classify_wind(wind_mph)
    rain_level = classify_rain(rain_in_hr)
    snow_level = classify_snow(snow_in_hr)
    base_level = _max_risk_level(wind_level, rain_level, snow_level)

    load_override_level = base_level
    load_rule_applied = None

    if wind_mph >= 55.0:
        load_override_level = "no_travel"
    elif 45.0 <= wind_mph < 55.0 and load_weight_lbs > 30000:
        load_override_level = "no_travel"
        if RISK_SCORES["no_travel"] > RISK_SCORES[base_level]:
            load_rule_applied = "Wind 45 to 54 mph with load over 30,000 lb upgrades risk to No Travel"
    elif 35.0 <= wind_mph < 45.0 and load_weight_lbs > 40000:
        load_override_level = "severe"
        if RISK_SCORES["severe"] > RISK_SCORES[base_level]:
            load_rule_applied = "Wind 35 to 44 mph with load over 40,000 lb upgrades risk to Severe"

    final_level = _max_risk_level(base_level, load_override_level)

    return CheckpointRisk(
        base_level=base_level,
        level=final_level,
        score=RISK_SCORES[final_level],
        wind_level=wind_level,
        rain_level=rain_level,
        snow_level=snow_level,
        load_rule_applied=load_rule_applied,
    )


def summarize_route_risk(checkpoints: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate mileage per risk bucket and compute distance-weighted average risk."""
    miles_by_level = {level: 0.0 for level in RISK_LEVELS}
    weighted_score_sum = 0.0
    total_segment_miles = 0.0
    max_score = 0
    has_load_upgrade = False

    for cp in checkpoints:
        seg_miles = float(cp.get("segment_miles", 0.0))
        level = cp["risk_level"]
        score = int(cp["risk_score"])

        miles_by_level[level] += seg_miles
        weighted_score_sum += score * seg_miles
        total_segment_miles += seg_miles
        if score > max_score:
            max_score = score
        if cp.get("load_rule_applied"):
            has_load_upgrade = True

    average_risk = (weighted_score_sum / total_segment_miles) if total_segment_miles > 0 else 0.0

    return {
        "no_travel_miles": round(miles_by_level["no_travel"], 2),
        "severe_miles": round(miles_by_level["severe"], 2),
        "high_miles": round(miles_by_level["high"], 2),
        "moderate_miles": round(miles_by_level["moderate"], 2),
        "low_miles": round(miles_by_level["low"], 2),
        "average_risk": round(average_risk, 3),
        "max_risk_level": RISK_LEVELS[max_score],
        "max_risk_label": RISK_LABELS[RISK_LEVELS[max_score]],
        "has_load_upgrade": has_load_upgrade,
    }


def route_sort_key(route: dict[str, Any]) -> tuple[float, float, float, float, float]:
    """
    Rank routes by safety first, then travel time:
    1. Fewest No Travel miles (keeps impassable routes below passable ones)
    2. Fewest Severe miles
    3. Fewest High miles
    4. Lowest average risk
    5. Shortest travel time
    """
    summary = route["risk_summary"]
    return (
        float(summary["no_travel_miles"]),
        float(summary["severe_miles"]),
        float(summary["high_miles"]),
        float(summary["average_risk"]),
        float(route["duration_minutes"]),
    )


def build_recommendation_reason(
    best_route: dict[str, Any],
    all_routes: list[dict[str, Any]],
) -> str:
    """Create a plain summary explaining why the recommended route won."""
    best_summary = best_route["risk_summary"]
    if best_summary["no_travel_miles"] > 0:
        if all(r["risk_summary"]["no_travel_miles"] > 0 for r in all_routes):
            return (
                f"All routes show No Travel conditions. {best_route['name']} has the fewest "
                f"No Travel miles ({best_summary['no_travel_miles']:.1f} mi) and should wait for conditions to clear."
            )
        return f"{best_route['name']} avoids No Travel zones."

    if len(all_routes) == 1:
        return f"{best_route['name']} is the only route returned for this trip."

    runner_up = all_routes[1]
    ru_summary = runner_up["risk_summary"]

    if best_summary["severe_miles"] < ru_summary["severe_miles"]:
        return (
            f"Lowest Severe exposure ({best_summary['severe_miles']:.1f} mi vs "
            f"{ru_summary['severe_miles']:.1f} mi on {runner_up['name']})."
        )
    if best_summary["high_miles"] < ru_summary["high_miles"]:
        return (
            f"Fewest High risk miles ({best_summary['high_miles']:.1f} mi vs "
            f"{ru_summary['high_miles']:.1f} mi on {runner_up['name']})."
        )
    if best_summary["average_risk"] < ru_summary["average_risk"]:
        return (
            f"Lowest average weather risk ({best_summary['average_risk']:.2f} vs "
            f"{ru_summary['average_risk']:.2f} on {runner_up['name']})."
        )
    return (
        f"Tied on weather risk, fastest travel time at {round(best_route['duration_minutes'])} min."
    )
