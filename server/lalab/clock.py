"""The learning day starts in the early morning, so that a late session still counts for today."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo


class Clock:
    def __init__(self, timezone: str, day_start_hour: int) -> None:
        self._zone = ZoneInfo(timezone)
        self._start = timedelta(hours=day_start_hour)

    def learning_day(self, now: datetime) -> date:
        # Drop the zone first: this is wall-clock arithmetic, unaffected by daylight saving.
        return (now.astimezone(self._zone).replace(tzinfo=None) - self._start).date()
