"""Session-local countdowns for study blocks and breaks."""

from dataclasses import dataclass, field
from math import ceil
from time import monotonic


@dataclass
class FocusTimer:
    """Measure active time independently of Streamlit's refresh frequency."""

    duration_minutes: int
    course_code: str | None = None
    concept: str | None = None
    is_break: bool = False
    _started_at: float | None = field(default=None, init=False)
    _elapsed: float | None = field(default=None, init=False)

    def __post_init__(self):
        """Require whole minutes for both custom and scheduled sessions."""

        if type(self.duration_minutes) is not int or self.duration_minutes < 1:
            raise ValueError("Duration must be a positive number of whole minutes")

    @property
    def total_seconds(self):
        return self.duration_minutes * 60

    @property
    def remaining_seconds(self):
        """Round up for display and preserve fractional seconds across pauses."""

        elapsed = self._elapsed or 0.0
        if self._started_at is not None:
            elapsed += monotonic() - self._started_at

        return max(0, ceil(self.total_seconds - elapsed))

    @property
    def status(self):
        if self.remaining_seconds == 0:
            return "Complete"
        if self._started_at is not None:
            return "Running"
        return "Ready" if self._elapsed is None else "Paused"

    def start(self):
        """Start or resume without restarting a running or completed timer."""

        if self._started_at is None and self.remaining_seconds:
            self._started_at = monotonic()

    def pause(self):
        """Accumulate active time only once per pause."""

        if self._started_at is not None:
            self._elapsed = (self._elapsed or 0.0) + (monotonic() - self._started_at)
            self._started_at = None

    def reset(self):
        """Restore the original duration without starting another countdown."""

        self._elapsed = None
        self._started_at = None


def format_countdown(seconds):
    """Show hours only when needed."""

    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    prefix = f"{hours}:" if hours else ""
    return f"{prefix}{minutes:02d}:{seconds:02d}"
