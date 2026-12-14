# Pathfinder - Settings Service Tests

import pytest

from services.settings_service import SettingsService

# Fictional calendar feed
DEMO_FEED = "https://canvas.example.com/calendar.ics"


# Create an isolated settings service
@pytest.fixture
def service(tmp_path):

    return SettingsService(data_dir=tmp_path)


# Test default application settings
def test_default_settings(service):

    settings = service.load_settings()

    assert settings["canvas_enabled"] is False

    assert settings["canvas_feed_url"] == ""

    assert settings["estimation_mode"] == "manual"

    assert settings["timezone"] == "America/Vancouver"


# Test initialization of settings
def test_initialize_settings(service):

    service.initialize_settings()

    settings = service.load_settings()

    assert settings["canvas_enabled"] is False


# Test enabling Canvas
def test_enable_canvas(service):

    service.enable_canvas(DEMO_FEED)

    assert service.is_canvas_enabled() is True

    assert service.get_canvas_feed_url() == DEMO_FEED


# Test disabling Canvas
def test_disable_canvas(service):

    service.enable_canvas(DEMO_FEED)

    service.disable_canvas()

    assert service.is_canvas_enabled() is False

    assert service.get_canvas_feed_url() is None


# Test that disabling Canvas retains the saved feed
def test_disable_preserves_feed(service):

    service.enable_canvas(DEMO_FEED)

    service.disable_canvas()

    settings = service.load_settings()

    assert settings["canvas_feed_url"] == DEMO_FEED


# Test disconnecting Canvas completely
def test_disconnect_canvas(service):

    service.enable_canvas(DEMO_FEED)

    service.disconnect_canvas()

    settings = service.load_settings()

    assert settings["canvas_enabled"] is False

    assert settings["canvas_feed_url"] == ""

    assert service.get_canvas_feed_url() is None


# Test normalization of Canvas subscription URLs
def test_normalize_canvas_feed(service):

    service.enable_canvas(
        "webcal://canvas.example.com/calendar.ics"
    )

    assert service.get_canvas_feed_url() == DEMO_FEED


# Test rejection of insecure calendar URLs
def test_invalid_canvas_feed(service):

    with pytest.raises(ValueError):

        service.enable_canvas(
            "http://canvas.example.com/calendar.ics"
        )


# Test that enabling Canvas requires a feed
def test_missing_canvas_feed(service):

    with pytest.raises(ValueError):

        service.update_settings(
            canvas_enabled=True,
            canvas_feed_url="",
        )


# Test supported estimation preferences
@pytest.mark.parametrize(
    "mode",
    ["manual", "ai"],
)
def test_estimation_mode(service, mode):

    service.set_estimation_mode(mode)

    assert service.get_estimation_mode() == mode


# Test rejection of an unsupported estimation mode
def test_invalid_estimation_mode(service):

    with pytest.raises(ValueError):

        service.set_estimation_mode("automatic")


# Test AI estimation preference when Canvas is enabled
def test_ai_estimation_enabled(service):

    service.enable_canvas(DEMO_FEED)

    service.set_estimation_mode("ai")

    assert service.is_ai_estimation_enabled() is True


# Test that AI estimation requires Canvas
def test_ai_requires_canvas(service):

    service.set_estimation_mode("ai")

    assert service.is_ai_estimation_enabled() is False


# Test that manual mode disables AI estimation
def test_manual_disables_ai(service):

    service.enable_canvas(DEMO_FEED)

    service.set_estimation_mode("manual")

    assert service.is_ai_estimation_enabled() is False


# Test updating the application timezone
def test_update_timezone(service):

    service.set_timezone("America/Toronto")

    assert (
        service.load_settings()["timezone"]
        == "America/Toronto"
    )


# Test rejection of invalid timezones
def test_invalid_timezone(service):

    with pytest.raises(ValueError):

        service.set_timezone("Invalid/Timezone")


# Test updating multiple settings simultaneously
def test_update_multiple_settings(service):

    service.update_settings(
        canvas_enabled=True,
        canvas_feed_url=DEMO_FEED,
        estimation_mode="ai",
        timezone="UTC",
    )

    settings = service.load_settings()

    assert settings["canvas_enabled"] is True

    assert settings["canvas_feed_url"] == DEMO_FEED

    assert settings["estimation_mode"] == "ai"

    assert settings["timezone"] == "UTC"


# Test that settings persist between application launches
def test_settings_persistence(service, tmp_path):

    service.enable_canvas(DEMO_FEED)

    service.set_estimation_mode("ai")

    service.set_timezone("UTC")

    new_service = SettingsService(
        data_dir=tmp_path
    )

    assert new_service.is_canvas_enabled() is True

    assert new_service.get_canvas_feed_url() == DEMO_FEED

    assert new_service.get_estimation_mode() == "ai"

    assert new_service.load_settings()["timezone"] == "UTC"


# Test that updating one setting preserves other settings
def test_preserve_other_settings(service):

    service.enable_canvas(DEMO_FEED)

    service.set_timezone("UTC")

    service.set_estimation_mode("ai")

    settings = service.load_settings()

    assert settings["canvas_enabled"] is True

    assert settings["canvas_feed_url"] == DEMO_FEED

    assert settings["timezone"] == "UTC"


# Test that invalid updates preserve existing settings
def test_invalid_update_preserves_settings(service):

    service.enable_canvas(DEMO_FEED)

    original = service.load_settings()

    with pytest.raises(ValueError):

        service.set_estimation_mode("invalid")

    assert service.load_settings() == original


# Test resetting the application preferences
def test_reset_settings(service):

    service.enable_canvas(DEMO_FEED)

    service.set_estimation_mode("ai")

    service.set_timezone("UTC")

    service.reset_settings()

    settings = service.load_settings()

    assert settings["canvas_enabled"] is False

    assert settings["canvas_feed_url"] == ""

    assert settings["estimation_mode"] == "manual"

    assert settings["timezone"] == "America/Vancouver"
