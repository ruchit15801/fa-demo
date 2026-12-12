from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from routing.risk import (
    classify_rain,
    classify_snow,
    classify_wind,
    evaluate_checkpoint_risk,
    route_sort_key,
    summarize_route_risk,
)
from routing.services.routing import sample_route_checkpoints
from routing.services.weather import WeatherError, _fetch_weather_batch


class RiskClassificationTests(TestCase):
    def test_wind_thresholds(self):
        self.assertEqual(classify_wind(0), "low")
        self.assertEqual(classify_wind(24.9), "low")
        self.assertEqual(classify_wind(25.0), "moderate")
        self.assertEqual(classify_wind(34.9), "moderate")
        self.assertEqual(classify_wind(35.0), "high")
        self.assertEqual(classify_wind(44.9), "high")
        self.assertEqual(classify_wind(45.0), "severe")
        self.assertEqual(classify_wind(54.9), "severe")
        self.assertEqual(classify_wind(55.0), "no_travel")

    def test_rain_thresholds(self):
        self.assertEqual(classify_rain(0.09), "low")
        self.assertEqual(classify_rain(0.10), "moderate")
        self.assertEqual(classify_rain(0.24), "moderate")
        self.assertEqual(classify_rain(0.25), "high")
        self.assertEqual(classify_rain(0.49), "high")
        self.assertEqual(classify_rain(0.50), "severe")
        self.assertEqual(classify_rain(1.00), "severe")
        self.assertEqual(classify_rain(1.01), "no_travel")

    def test_snow_thresholds(self):
        self.assertEqual(classify_snow(0.49), "low")
        self.assertEqual(classify_snow(0.50), "moderate")
        self.assertEqual(classify_snow(0.99), "moderate")
        self.assertEqual(classify_snow(1.00), "high")
        self.assertEqual(classify_snow(1.99), "high")
        self.assertEqual(classify_snow(2.00), "severe")
        self.assertEqual(classify_snow(3.00), "severe")
        self.assertEqual(classify_snow(3.01), "no_travel")

    def test_load_rules_upgrade_risk(self):
        # 40 mph wind with 45,000 lb (> 40,000 lb) -> Severe
        heavy = evaluate_checkpoint_risk(40.0, 0.0, 0.0, 45000)
        self.assertEqual(heavy.base_level, "high")
        self.assertEqual(heavy.level, "severe")
        self.assertIsNotNone(heavy.load_rule_applied)

        # 40 mph wind with exactly 40,000 lb -> stays High
        exact = evaluate_checkpoint_risk(40.0, 0.0, 0.0, 40000)
        self.assertEqual(exact.level, "high")
        self.assertIsNone(exact.load_rule_applied)

        # 48 mph wind with 31,000 lb (> 30,000 lb) -> No Travel
        mid_heavy = evaluate_checkpoint_risk(48.0, 0.0, 0.0, 31000)
        self.assertEqual(mid_heavy.base_level, "severe")
        self.assertEqual(mid_heavy.level, "no_travel")
        self.assertIsNotNone(mid_heavy.load_rule_applied)

        # >= 55 mph wind -> No Travel for any load
        empty_truck = evaluate_checkpoint_risk(55.0, 0.0, 0.0, 0)
        self.assertEqual(empty_truck.level, "no_travel")


class RouteRecommendationTests(TestCase):
    def test_ranking_tie_breakers(self):
        route_fast_severe = {
            "id": "r1",
            "duration_minutes": 180,
            "risk_summary": {
                "no_travel_miles": 0.0,
                "severe_miles": 10.0,
                "high_miles": 0.0,
                "average_risk": 0.5,
            },
        }
        route_slower_high = {
            "id": "r2",
            "duration_minutes": 210,
            "risk_summary": {
                "no_travel_miles": 0.0,
                "severe_miles": 0.0,
                "high_miles": 25.0,
                "average_risk": 0.7,
            },
        }
        route_lowest_high = {
            "id": "r3",
            "duration_minutes": 230,
            "risk_summary": {
                "no_travel_miles": 0.0,
                "severe_miles": 0.0,
                "high_miles": 10.0,
                "average_risk": 0.8,
            },
        }
        ranked = sorted([route_fast_severe, route_slower_high, route_lowest_high], key=route_sort_key)
        self.assertEqual([r["id"] for r in ranked], ["r3", "r2", "r1"])

    def test_summarize_route_risk_mileage(self):
        checkpoints = [
            {"segment_miles": 12.5, "risk_level": "low", "risk_score": 0, "load_rule_applied": None},
            {"segment_miles": 25.0, "risk_level": "high", "risk_score": 2, "load_rule_applied": None},
            {"segment_miles": 12.5, "risk_level": "severe", "risk_score": 3, "load_rule_applied": "rule"},
        ]
        summary = summarize_route_risk(checkpoints)
        self.assertEqual(summary["low_miles"], 12.5)
        self.assertEqual(summary["high_miles"], 25.0)
        self.assertEqual(summary["severe_miles"], 12.5)
        self.assertTrue(summary["has_load_upgrade"])
        # (0*12.5 + 2*25 + 3*12.5) / 50 = 87.5 / 50 = 1.75
        self.assertEqual(summary["average_risk"], 1.75)


class CheckpointSamplingTests(TestCase):
    def test_sampling_intervals_preserve_total_miles(self):
        raw_route = {
            "distance": 160934.4,  # 100 miles
            "duration": 5400.0,    # 90 minutes
            "geometry": {
                "type": "LineString",
                "coordinates": [[-105.0, 39.7], [-104.0, 39.7], [-103.1, 39.7]],
            },
            "legs": [
                {
                    "steps": [
                        {
                            "distance": 160934.4,
                            "duration": 5400.0,
                            "name": "I-70 E",
                            "geometry": {
                                "type": "LineString",
                                "coordinates": [[-105.0, 39.7], [-104.0, 39.7], [-103.1, 39.7]],
                            },
                        }
                    ]
                }
            ],
        }
        dep = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
        for interval in (10, 25, 50):
            cps, miles, mins = sample_route_checkpoints(raw_route, dep, interval)
            self.assertAlmostEqual(miles, 100.0, places=1)
            self.assertAlmostEqual(mins, 90.0, places=1)
            self.assertAlmostEqual(sum(c["segment_miles"] for c in cps), 100.0, places=0)
            self.assertEqual(cps[0]["mile_marker"], 0.0)
            self.assertAlmostEqual(cps[-1]["mile_marker"], 100.0, places=1)


class AnalyzeRoutesAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()

    @patch("routing.views.enrich_routes_and_heatmap")
    @patch("routing.views.fetch_three_routes")
    def test_analyze_endpoint_ranks_three_routes(self, mock_fetch_routes, mock_enrich):
        def make_route(coords, dist_m, dur_s, road_name):
            return {
                "distance": dist_m,
                "duration": dur_s,
                "geometry": {"type": "LineString", "coordinates": coords},
                "legs": [
                    {
                        "steps": [
                            {
                                "distance": dist_m,
                                "duration": dur_s,
                                "name": road_name,
                                "geometry": {"type": "LineString", "coordinates": coords},
                            }
                        ]
                    }
                ],
            }

        mock_fetch_routes.return_value = [
            make_route([[-105.0, 39.7], [-104.0, 39.7]], 80467.2, 3000.0, "I-70"),
            make_route([[-105.0, 39.7], [-104.5, 40.0], [-104.0, 39.7]], 96560.6, 3600.0, "I-80"),
            make_route([[-105.0, 39.7], [-104.5, 39.4], [-104.0, 39.7]], 104607.3, 3900.0, "US-285"),
        ]

        def fake_enrich(route_items, dep_utc, load_lbs):
            for idx, route in enumerate(route_items):
                for cp in route["checkpoints"]:
                    cp.pop("eta_dt", None)
                    # Make route 2 (index 1) cleanest, route 1 (index 0) severe, route 3 (index 2) high
                    if idx == 0:
                        cp.update({"wind_mph": 48, "wind_gusts_mph": 55, "rain_in_hr": 0, "snow_in_hr": 0, "temperature_f": 32, "base_risk_level": "severe", "risk_level": "severe", "risk_label": "Severe", "risk_score": 3, "wind_level": "severe", "rain_level": "low", "snow_level": "low", "load_rule_applied": None})
                    elif idx == 1:
                        cp.update({"wind_mph": 12, "wind_gusts_mph": 18, "rain_in_hr": 0, "snow_in_hr": 0, "temperature_f": 45, "base_risk_level": "low", "risk_level": "low", "risk_label": "Low", "risk_score": 0, "wind_level": "low", "rain_level": "low", "snow_level": "low", "load_rule_applied": None})
                    else:
                        cp.update({"wind_mph": 36, "wind_gusts_mph": 42, "rain_in_hr": 0, "snow_in_hr": 0, "temperature_f": 38, "base_risk_level": "high", "risk_level": "high", "risk_label": "High", "risk_score": 2, "wind_level": "high", "rain_level": "low", "snow_level": "low", "load_rule_applied": None})
            return {"timestamps": [], "points": []}

        mock_enrich.side_effect = fake_enrich

        departure = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        res = self.client.post(
            "/api/routes/analyze/",
            {
                "origin": {"lat": 39.7392, "lon": -104.9903, "label": "Denver, CO"},
                "destination": {"lat": 39.7392, "lon": -103.5, "label": "Limon, CO"},
                "departure_time": departure,
                "load_weight_lbs": 35000,
                "sample_interval_miles": 25,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(len(body["routes"]), 3)
        self.assertEqual(body["recommended_route_id"], "route-2")
        self.assertTrue(body["routes"][0]["is_recommended"])
        self.assertEqual(body["routes"][0]["risk_summary"]["severe_miles"], 0.0)


class WeatherFallbackTests(TestCase):
    @patch("routing.services.weather._fetch_met_norway_point")
    @patch("routing.services.weather._fetch_open_meteo_chunk")
    def test_falls_back_to_met_norway_when_open_meteo_rate_limits(self, mock_om, mock_met):
        mock_om.side_effect = WeatherError("Open-Meteo returned HTTP 429.")
        mock_met.return_value = {
            "hourly": {
                "time": ["2026-12-12T12:00:00+00:00"],
                "wind_speed_10m": [15.0],
                "wind_gusts_10m": [20.0],
                "rain": [0.0],
                "snowfall": [0.0],
                "temperature_2m": [40.0],
            }
        }
        series = _fetch_weather_batch([(39.75, -105.0)], "2026-12-12", "2026-12-14")
        self.assertEqual(len(series), 1)
        self.assertEqual(series[0]["hourly"]["wind_speed_10m"][0], 15.0)
        mock_met.assert_called_once_with(39.75, -105.0)
