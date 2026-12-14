"""
Pathfinder - Canvas Calendar Service

Retrieves Canvas calendar feeds using iCal,
parses calendar events, and identifies upcoming
assignments, quizzes, exams, and academic deadlines.
"""

import re
from datetime import date, datetime, timedelta
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import requests
from icalendar import Calendar

# Default calendar configuration
DEFAULT_TIMEZONE = "America/Vancouver"
REQUEST_TIMEOUT = 15


# Keywords used to categorize academic events
EVENT_KEYWORDS = {
    "Assignment": [
        "assignment",
        "homework",
        "problem set",
    ],
    "Project": [
        "project",
        "milestone",
        "presentation",
    ],
    "Lab": [
        "lab",
        "laboratory",
    ],
    "Quiz": [
        "quiz",
    ],
    "Exam": [
        "exam",
        "midterm",
        "final",
        "test",
    ],
    "Discussion": [
        "discussion",
    ],
}


# Validate and normalize a calendar feed URL
def normalize_feed_url(feed_url):

    feed_url = feed_url.strip()

    # Convert calendar subscription links to HTTPS
    if feed_url.startswith("webcal://"):
        feed_url = "https://" + feed_url[len("webcal://"):]

    parsed = urlparse(feed_url)

    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("A valid HTTPS calendar feed URL is required")

    if parsed.username or parsed.password:
        raise ValueError("Invalid calendar feed URL")

    return feed_url


# Identify the category of a calendar event
def classify_event(title, source_url="", uid=""):

    title = title.lower()
    source_url = source_url.lower()
    uid = uid.lower()

    # Check for recognizable assessment keywords
    for category, keywords in EVENT_KEYWORDS.items():

        for keyword in keywords:

            pattern = rf"\b{re.escape(keyword)}\b"

            if re.search(pattern, title):
                return category

    # Use Canvas assignment identifiers when available
    if "/assignments/" in source_url or "assignment" in uid:
        return "Assignment"

    if "/quizzes/" in source_url or "quiz" in uid:
        return "Quiz"

    # Unrecognized events require user review
    return "Other"


# Extract a potential course identifier from an event title
def extract_course(title):

    match = re.search(
        r"\[([^\]]+)\]\s*$",
        title,
    )

    if match:
        return match.group(1).strip()

    # Attempt to identify a standard course code
    match = re.search(
        r"\b([A-Z]{2,5})[\s_-]+(\d{3}[A-Z]?)\b",
        title,
    )

    if match:
        return f"{match.group(1)} {match.group(2)}"

    return "Unknown"


# Convert an iCal date or datetime into a local datetime
def normalize_datetime(value, timezone):

    if isinstance(value, datetime):

        if value.tzinfo is None:
            return value.replace(tzinfo=timezone)

        return value.astimezone(timezone)

    if isinstance(value, date):

        return datetime.combine(
            value,
            datetime.min.time(),
            tzinfo=timezone,
        )

    raise ValueError("Invalid calendar event date")


class CanvasService:
    """
    Provides read-only access to academic calendar events
    through a private Canvas iCal subscription URL.
    """

    # Initialize the calendar service
    def __init__(
        self,
        feed_url=None,
        timezone=DEFAULT_TIMEZONE,
    ):

        self.feed_url = (
            normalize_feed_url(feed_url)
            if feed_url
            else None
        )

        self.timezone = ZoneInfo(timezone)

    # Retrieve the calendar feed
    def fetch_calendar(self):

        if not self.feed_url:
            raise ValueError("No calendar feed configured")

        try:

            response = requests.get(
                self.feed_url,
                timeout=REQUEST_TIMEOUT,
                allow_redirects=False,
            )

        except requests.RequestException:

            # Do not expose private feed URLs in error messages
            raise RuntimeError(
                "Unable to connect to the calendar feed"
            ) from None

        if response.status_code != 200:

            raise RuntimeError(
                f"Calendar request failed "
                f"(HTTP {response.status_code})"
            )

        return response.content

    # Parse raw iCal calendar data
    def parse_calendar(self, calendar_data):

        try:

            calendar = Calendar.from_ical(calendar_data)

        except Exception:  # noqa: BLE001

            raise ValueError(
                "The supplied feed does not contain valid iCal data"
            ) from None

        events = {}

        for component in calendar.walk("VEVENT"):

            # Ignore cancelled events
            status = str(component.get("STATUS", ""))

            if status.upper() == "CANCELLED":
                continue

            if "DTSTART" not in component:
                continue

            uid = str(component.get("UID", "")).strip()

            if not uid:
                continue

            title = str(
                component.get("SUMMARY", "Untitled Event")
            )

            description = str(
                component.get("DESCRIPTION", "")
            )

            source_url = str(
                component.get("URL", "")
            )

            start_value = component.decoded("DTSTART")

            start_datetime = normalize_datetime(
                start_value,
                self.timezone,
            )

            # Distinguish all-day events from timed events
            all_day = not isinstance(start_value, datetime)

            end_datetime = None

            if "DTEND" in component:

                end_datetime = normalize_datetime(
                    component.decoded("DTEND"),
                    self.timezone,
                ).isoformat()

            category = classify_event(
                title,
                source_url,
                uid,
            )

            # Preserve recurrence identifiers when supplied
            recurrence_id = str(
                component.get("RECURRENCE-ID", "")
            )

            event_id = (
                f"{uid}:{recurrence_id}"
                if recurrence_id
                else uid
            )

            events[event_id] = {
                "id": event_id,
                "title": title,
                "course": extract_course(title),
                "category": category,
                "description": description,
                "start_datetime": start_datetime.isoformat(),
                "end_datetime": end_datetime,
                "all_day": all_day,
                "source": "Canvas",
            }

        return sorted(
            events.values(),
            key=lambda event: event["start_datetime"],
        )

    # Retrieve and parse the configured calendar
    def get_events(self):

        calendar_data = self.fetch_calendar()

        return self.parse_calendar(calendar_data)

    # Filter events to a selected date range
    def filter_events(
        self,
        events,
        start_date=None,
        end_date=None,
    ):

        if start_date is None:
            start_date = datetime.now(self.timezone).date()

        if end_date is None:
            end_date = start_date + timedelta(days=30)

        if end_date < start_date:
            raise ValueError("Invalid calendar date range")

        filtered_events = []

        for event in events:

            event_date = datetime.fromisoformat(
                event["start_datetime"]
            ).date()

            if start_date <= event_date <= end_date:
                filtered_events.append(event)

        return filtered_events

    # Return upcoming calendar events
    def get_upcoming_events(self, days=30):

        if not isinstance(days, int) or days < 0:
            raise ValueError("Days must be a non-negative integer")

        today = datetime.now(self.timezone).date()

        return self.filter_events(
            events=self.get_events(),
            start_date=today,
            end_date=today + timedelta(days=days),
        )


def create_demo_calendar():
    """
    Generate a fictional COSC 111 calendar feed for automated
    testing without accessing a real Canvas account.

    Retained as a reusable test data generator.
    """

    today = date.today()

    assignment_date = (
        today + timedelta(days=2)
    ).strftime("%Y%m%d")

    lab_date = (
        today + timedelta(days=3)
    ).strftime("%Y%m%d")

    quiz_date = (
        today + timedelta(days=4)
    ).strftime("%Y%m%d")

    exam_date = (
        today + timedelta(days=6)
    ).strftime("%Y%m%d")

    return f"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Pathfinder//Demo Calendar//EN
BEGIN:VEVENT
UID:assignment-1@pathfinder
DTSTAMP:20260101T000000Z
SUMMARY:Assignment 4 - Banking Application [COSC 111]
DTSTART;VALUE=DATE:{assignment_date}
DESCRIPTION:Implement a banking application using functions.
END:VEVENT
BEGIN:VEVENT
UID:lab-8@pathfinder
DTSTAMP:20260101T000000Z
SUMMARY:Lab 8 - Functions [COSC 111]
DTSTART;VALUE=DATE:{lab_date}
DESCRIPTION:Implement and test three functions.
END:VEVENT
BEGIN:VEVENT
UID:quiz-5@pathfinder
DTSTAMP:20260101T000000Z
SUMMARY:Quiz 5 - Loops [COSC 111]
DTSTART;VALUE=DATE:{quiz_date}
END:VEVENT
BEGIN:VEVENT
UID:exam-1@pathfinder
DTSTAMP:20260101T000000Z
SUMMARY:Final Exam [COSC 111]
DTSTART;VALUE=DATE:{exam_date}
END:VEVENT
END:VCALENDAR
"""
