"""
Pathfinder - Application Settings Service

Manages persistent application preferences, optional
Canvas integration, and assignment estimation settings.
"""

import json
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from services.canvas_service import normalize_feed_url
from services.data_service import DATA_DIR, DataService

# Default application settings
DEFAULT_SETTINGS = {
    "canvas_enabled": False,
    "canvas_feed_url": "",
    "estimation_mode": "manual",
    "timezone": "America/Vancouver",
}


# Available workload estimation modes
ESTIMATION_MODES = [
    "manual",
    "ai",
]


class SettingsService:
    """
    Manages the validation, storage, and retrieval
    of persistent application settings.
    """

    # Initialize settings storage
    def __init__(self, data_dir=DATA_DIR):

        self.data_dir = Path(data_dir)
        self.data_service = DataService(self.data_dir)
        self.settings_file = self.data_dir / "settings.json"

    # Load saved settings or return default settings
    def load_settings(self):

        settings = DEFAULT_SETTINGS.copy()

        if not self.settings_file.exists():
            return settings

        content = self.settings_file.read_text(
            encoding="utf-8"
        )

        if not content.strip():
            return settings

        try:

            saved_settings = json.loads(content)

        except json.JSONDecodeError as error:

            raise ValueError(
                "Invalid application settings file"
            ) from error

        if not isinstance(saved_settings, dict):
            raise ValueError("Settings must be a JSON object")  # noqa: TRY004

        settings.update(saved_settings)

        return self.validate_settings(settings)

    # Validate application settings
    def validate_settings(self, settings):

        settings = settings.copy()

        for key in settings:

            if key not in DEFAULT_SETTINGS:
                raise ValueError(f"Unknown setting: {key}")

        for key in DEFAULT_SETTINGS:

            if key not in settings:
                raise ValueError(f"Missing setting: {key}")

        if not isinstance(settings["canvas_enabled"], bool):
            raise ValueError("Canvas enabled must be a boolean")  # noqa: TRY004

        if not isinstance(settings["canvas_feed_url"], str):
            raise ValueError("Canvas feed URL must be a string")  # noqa: TRY004

        if settings["estimation_mode"] not in ESTIMATION_MODES:
            raise ValueError("Invalid estimation mode")

        feed_url = settings["canvas_feed_url"].strip()

        if feed_url:
            feed_url = normalize_feed_url(feed_url)

        if settings["canvas_enabled"] and not feed_url:

            raise ValueError(
                "A calendar feed URL is required "
                "to enable Canvas Sync"
            )

        settings["canvas_feed_url"] = feed_url

        # Validate the configured timezone
        try:

            ZoneInfo(settings["timezone"])

        except (ZoneInfoNotFoundError, ValueError, TypeError):

            raise ValueError("Invalid timezone") from None

        return settings

    # Save the complete settings configuration
    def save_settings(self, settings):

        validated_settings = self.validate_settings(settings)

        self.data_service.save_json(
            self.settings_file,
            validated_settings,
        )

        return validated_settings

    # Update selected settings without changing other preferences
    def update_settings(self, **changes):

        settings = self.load_settings()

        for key, value in changes.items():

            if key not in DEFAULT_SETTINGS:
                raise ValueError(f"Unknown setting: {key}")

            settings[key] = value

        return self.save_settings(settings)

    # Enable Canvas Sync using a calendar feed URL
    def enable_canvas(self, feed_url):

        return self.update_settings(
            canvas_enabled=True,
            canvas_feed_url=feed_url,
        )

    # Disable Canvas Sync without deleting the saved URL
    def disable_canvas(self):

        return self.update_settings(
            canvas_enabled=False,
        )

    # Disable Canvas Sync and remove the saved URL
    def disconnect_canvas(self):

        return self.update_settings(
            canvas_enabled=False,
            canvas_feed_url="",
        )

    # Check whether Canvas Sync is enabled
    def is_canvas_enabled(self):

        settings = self.load_settings()

        return settings["canvas_enabled"]

    # Retrieve the feed URL only when Canvas Sync is enabled
    def get_canvas_feed_url(self):

        settings = self.load_settings()

        if not settings["canvas_enabled"]:
            return None

        return settings["canvas_feed_url"]

    # Change the assignment estimation mode
    def set_estimation_mode(self, mode):

        return self.update_settings(
            estimation_mode=mode,
        )

    # Retrieve the selected estimation mode
    def get_estimation_mode(self):

        settings = self.load_settings()

        return settings["estimation_mode"]

    # Check whether AI workload estimation is enabled
    def is_ai_estimation_enabled(self):

        settings = self.load_settings()

        return (
            settings["canvas_enabled"]
            and settings["estimation_mode"] == "ai"
        )

    # Change the application timezone
    def set_timezone(self, timezone):

        return self.update_settings(
            timezone=timezone,
        )

    # Restore the default application settings
    def reset_settings(self):

        return self.save_settings(
            DEFAULT_SETTINGS.copy()
        )

    # Initialize the settings file
    def initialize_settings(self):

        settings = self.load_settings()

        return self.save_settings(settings)
