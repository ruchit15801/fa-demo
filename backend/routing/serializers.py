from datetime import datetime, timedelta, timezone
from rest_framework import serializers


class AnalyzeRouteSerializer(serializers.Serializer):
    origin = serializers.JSONField()
    destination = serializers.JSONField()
    departure_time = serializers.DateTimeField()
    load_weight_lbs = serializers.FloatField(min_value=0, max_value=200000)
    sample_interval_miles = serializers.ChoiceField(choices=[10, 25, 50], default=25)

    def validate_departure_time(self, value: datetime) -> datetime:
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        if value < now - timedelta(days=2):
            raise serializers.ValidationError(
                "Departure time cannot be more than 2 days in the past for forecast weather."
            )
        if value > now + timedelta(days=12):
            raise serializers.ValidationError(
                "Departure time must be within the next 12 days so hourly weather forecasts are available."
            )
        return value
