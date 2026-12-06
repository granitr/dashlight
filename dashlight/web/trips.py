"""Engine on/off detection from RPM readings, used to record and scan drives automatically."""
from __future__ import annotations

from typing import Optional


class TripDetector:
    """Feed RPM readings (None = no answer) with timestamps; get "start"/"end" once per trip.

    A trip starts when RPM stays above `on_rpm` for `on_s` seconds, and ends when RPM is at or
    below `on_rpm` (or the car doesn't answer) for `off_s` seconds.
    """

    def __init__(self, on_rpm: float = 400, on_s: float = 5, off_s: float = 30):
        self.on_rpm, self.on_s, self.off_s = on_rpm, on_s, off_s
        self.running = False
        self.started_at: Optional[float] = None   # when the current trip's engine first ran
        self._above_since: Optional[float] = None
        self._below_since: Optional[float] = None

    def update(self, t: float, rpm: Optional[float]) -> Optional[str]:
        on = rpm is not None and rpm > self.on_rpm
        if on:
            self._below_since = None
            if self._above_since is None:
                self._above_since = t
            if not self.running and t - self._above_since >= self.on_s:
                self.running, self.started_at = True, self._above_since
                return "start"
        else:
            self._above_since = None
            if self._below_since is None:
                self._below_since = t
            if self.running and t - self._below_since >= self.off_s:
                self.running = False
                return "end"
        return None

    def engine_seconds(self, now: float) -> float:
        """Seconds since the running trip's engine start (0 when no trip)."""
        return max(0.0, now - self.started_at) if self.started_at is not None else 0.0
