"""Focus timer behaviour and Streamlit integration with synthetic study data."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

from services.assignment_service import AssignmentService
from services.focus_timer import FocusTimer, format_countdown


@pytest.fixture
def clock(monkeypatch):
    """Advance only the timer's clock without sleeping or affecting Streamlit."""

    now = Mock(return_value=0.0)
    monkeypatch.setattr("services.focus_timer.monotonic", now)
    return now


@pytest.mark.parametrize("minutes", [0, -1, True, 1.5, "10"])
def test_invalid_duration(minutes):
    with pytest.raises(ValueError):
        FocusTimer(minutes)


@pytest.mark.parametrize("seconds, display", [
    (0, "00:00"),
    (59, "00:59"),
    (1500, "25:00"),
    (3600, "1:00:00"),
    (7384, "2:03:04"),
])
def test_countdown_format(seconds, display):
    assert format_countdown(seconds) == display


def test_elapsed_time_across_refreshes(clock):
    timer = FocusTimer(1)
    assert timer.status == "Ready"
    timer.start()
    clock.return_value = 17.9
    assert timer.remaining_seconds == 43
    timer.start()
    assert timer.remaining_seconds == 43
    clock.return_value = 59.99
    assert timer.remaining_seconds == 1
    clock.return_value = 60
    assert timer.status == "Complete"
    timer.start()
    clock.return_value = 180
    assert timer.remaining_seconds == 0
    assert timer.status == "Complete"


def test_multiple_pauses_preserve_fractional_time(clock):
    timer = FocusTimer(1)
    timer.start()
    timer.pause()
    assert timer.status == "Paused"
    timer.start()
    clock.return_value = 0.75
    timer.pause()
    clock.return_value = 400
    timer.pause()
    assert timer.remaining_seconds == 60
    timer.start()
    clock.return_value = 400.25
    assert timer.remaining_seconds == 59
    timer.pause()
    clock.return_value = 800
    timer.start()
    clock.return_value = 859
    assert timer.status == "Complete"


@pytest.mark.parametrize("elapsed", [10, 60, 90])
def test_reset(clock, elapsed):
    timer = FocusTimer(1, "TEST 101", "Loops")
    timer.start()
    clock.return_value = elapsed
    timer.reset()
    clock.return_value += 100
    assert timer.status == "Ready"
    assert timer.remaining_seconds == 60
    assert timer.concept == "Loops"
    timer.start()
    assert timer.status == "Running"


@pytest.fixture
def focus_app(tmp_path, monkeypatch, clock):
    """Use isolated application services without Canvas or Google Calendar."""

    service = AssignmentService(tmp_path)
    service.settings_service.set_timezone("UTC")
    monkeypatch.setattr("services.assignment_service.AssignmentService", lambda: service)
    monkeypatch.setattr("services.data_service.DataService", lambda: service.data_service)
    monkeypatch.setattr(
        "services.settings_service.SettingsService", lambda: service.settings_service
    )
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"),
        default_timeout=20,
    )
    app.session_state["active_page"] = "Focus Mode"
    return app, service.data_service


@pytest.fixture
def course_app(focus_app):
    app, data = focus_app
    data.save_course({
        "course_code": "TEST 101",
        "course_name": "Example",
        "exam_name": "Midterm",
        "exam_date": (datetime.now(UTC).date() + timedelta(days=3)).isoformat(),
        "concepts": [
            {"name": topic, "mastery": 25, "difficulty": "Hard"}
            for topic in ["Functions", "Loops", "Conditions"]
        ],
    })
    return app, data


def test_custom_timer_and_navigation(focus_app, clock):
    app, data = focus_app
    app.run()
    assert not app.exception
    app.radio(key="study_duration").set_value("Custom").run()
    app.number_input(key="custom_study").set_value(2).run()
    app.button(key="focus_start").click().run()
    assert not app.exception
    timer = app.session_state["focus_timer"]
    assert timer.remaining_seconds == 120
    clock.return_value = 15
    app.button(key="focus_play_pause").click().run()
    assert app.button(key="focus_play_pause").label == "Resume"
    clock.return_value = 300
    app.button(key="focus_play_pause").click().run()
    assert timer.remaining_seconds == 105
    app.button(key="nav_Study Planner").click().run()
    clock.return_value = 312
    app.button(key="nav_Focus Mode").click().run()
    assert any("01:33" in element.value for element in app.markdown)
    app.button(key="focus_reset").click().run()
    assert timer.status == "Ready"
    assert timer.remaining_seconds == 120
    app.button(key="focus_end").click().run()
    assert "focus_timer" not in app.session_state
    assert not data.load_history()


def test_study_completion_and_break(course_app, clock):
    app, data = course_app
    original = data.load_courses()
    app.run()
    app.selectbox(key="focus_concept_TEST 101").select("Loops").run()
    app.button(key="focus_start").click().run()
    timer = app.session_state["focus_timer"]
    assert timer.concept == "Loops"
    assert timer.duration_minutes == 25
    clock.return_value = 1500
    app.run()
    assert not app.exception
    assert app.success[0].value == "Study block complete."
    next(b for b in app.button if b.label == "Take a 5-minute break").click().run()
    assert app.session_state["focus_timer"].is_break
    clock.return_value += 300
    app.run()
    assert app.success[0].value == "Break complete."
    assert data.load_courses() == original
    assert data.load_history() == []


def test_standalone_break(course_app):
    app, _ = course_app
    app.run()
    app.radio(key="focus_type").set_value("Break").run()
    app.radio(key="break_duration").set_value("10 min").run()
    app.button(key="focus_start").click().run()
    timer = app.session_state["focus_timer"]
    assert timer.is_break
    assert timer.course_code is None
    assert timer.remaining_seconds == 600


def test_daily_plan_focus(course_app):
    app, _ = course_app
    app.session_state["active_page"] = "Study Planner"
    app.run()
    next(b for b in app.button if b.label == "Generate Study Plan").click().run()
    assert not app.exception
    app.button(key="daily_focus_1").click().run()
    assert not app.exception
    assert app.session_state["active_page"] == "Focus Mode"
    timer = app.session_state["focus_timer"]
    assert timer.course_code == "TEST 101"
    assert timer.concept == "Functions"
    assert timer.status == "Running"
    app.button(key="focus_play_pause").click().run()
    app.button(key="nav_Study Planner").click().run()
    app.button(key="daily_focus_2").click().run()
    assert app.session_state["focus_timer"] is timer
    assert timer.status == "Paused"


def test_multi_day_focus(course_app):
    app, _ = course_app
    app.session_state["active_page"] = "Study Planner"
    app.run()
    app.selectbox(key="planning_mode").select("Plan Until Exam").run()
    tomorrow = datetime.now(UTC).date() + timedelta(days=1)
    app.date_input[0].set_value(tomorrow)
    next(b for b in app.button if b.label == "Generate Schedule").click().run()
    assert not app.exception
    schedule = app.session_state["multi_day_schedule"]
    day = schedule["daily_plans"][0]
    assert day["date"] == tomorrow.isoformat()
    study = [event for event in day["events"] if event["event_type"] == "Study"]
    chosen = study[-1]
    app.selectbox(key=f"focus_block_{day['date']}").select(chosen).run()
    app.button(key=f"start_focus_{day['date']}").click().run()
    assert not app.exception
    timer = app.session_state["focus_timer"]
    assert timer.concept == chosen["concept"]
    assert timer.duration_minutes == chosen["duration_minutes"]
    assert timer.status == "Running"
    app.button(key="nav_Study Planner").click().run()
    assert not app.exception
    assert app.selectbox(key="planning_mode").value == "Plan Until Exam"
    assert app.date_input[0].value == tomorrow
    assert app.button(key=f"start_focus_{day['date']}").label == "Return to Focus Mode"


def test_daily_plan_restores_course_and_inputs(course_app):
    """Changing pages keeps the submitted plan and its non-default inputs."""

    app, data = course_app
    other = dict(data.load_courses()[0], course_code="TEST 202")
    data.save_course(other)
    app.session_state["active_page"] = "Study Planner"
    app.run()
    app.selectbox(key="planner_course").select("TEST 202").run()
    app.number_input[0].set_value(6.5)
    app.number_input[1].set_value(0.5)
    next(box for box in app.selectbox if "stressed" in box.label).select("Low")
    next(b for b in app.button if b.label == "Generate Study Plan").click().run()
    original = app.session_state["daily_plan"]
    app.button(key="nav_Focus Mode").click().run()
    app.button(key="nav_Study Planner").click().run()
    assert not app.exception
    assert app.selectbox(key="planner_course").value == "TEST 202"
    assert app.session_state["daily_plan"] is original
    assert app.number_input[0].value == 6.5
    assert app.number_input[1].value == 0.5
    assert next(box for box in app.selectbox if "stressed" in box.label).value == "Low"
    app.selectbox(key="planner_course").select("TEST 101").run()
    assert "daily_plan" not in app.session_state


def test_daily_plan_invalidated_after_mastery_change(course_app):
    """An updated course must not reuse a stale recommendation."""

    app, data = course_app
    app.session_state["active_page"] = "Study Planner"
    app.run()
    next(b for b in app.button if b.label == "Generate Study Plan").click().run()
    assert "daily_plan" in app.session_state
    app.button(key="nav_Focus Mode").click().run()
    data.update_mastery("TEST 101", "Loops", 95)
    app.button(key="nav_Study Planner").click().run()
    assert not app.exception
    assert "daily_plan" not in app.session_state
    assert not any(b.label == "Start Focus" for b in app.button)


def test_sidebar_timer_preserves_page(course_app, clock):
    """Show countdown and completion while another page remains active."""

    app, _ = course_app
    app.run()
    app.button(key="focus_start").click().run()
    clock.return_value = 24
    app.button(key="nav_Study Planner").click().run()
    assert not app.exception
    assert any("24:36" in item.value for item in app.sidebar.markdown)
    clock.return_value = 1501
    app.run()
    assert any("Focus complete" in item.value for item in app.sidebar.success)
    assert app.session_state["active_page"] == "Study Planner"
    app.button(key="nav_Focus Mode").click().run()
    assert app.button(key="focus_end").label == "New Timer"


def test_countdown_reaches_zero_during_render(focus_app, clock):
    """Simulate the final tick between drawing the controls and the live clock."""

    app, _ = focus_app
    timer = FocusTimer(1)
    timer.start()
    app.session_state["focus_timer"] = timer
    clock.side_effect = [59.9, 60, 60, 60, 60, 60]
    app.run()
    assert not app.exception
    assert app.success[0].value == "Study block complete."
    assert app.button(key="focus_end").label == "New Timer"


def test_daily_plan_calendar_snapshot(course_app):
    """Restoring a plan does not query the calendar until the user regenerates."""

    app, _ = course_app
    calendar = Mock()
    calendar.get_daily_availability.return_value = {"free_periods": []}
    app.session_state["google_calendar_service"] = calendar
    app.session_state["active_page"] = "Study Planner"
    app.run()
    next(b for b in app.button if b.label == "Generate Study Plan").click().run()
    assert not app.exception
    assert "daily_plan" in app.session_state
    app.button(key="nav_Focus Mode").click().run()
    app.button(key="nav_Study Planner").click().run()
    assert not app.exception
    assert "daily_plan" in app.session_state
    calendar.get_daily_availability.assert_called_once()
    app.selectbox(key="daily_availability_source").select("Manual").run()
    assert "daily_plan" not in app.session_state


def test_assignment_change_invalidates_plan(course_app):
    """Restoring a plan after a workload change requires a fresh recommendation."""

    app, data = course_app
    service = AssignmentService(data.data_dir)
    service.settings_service.enable_canvas("https://canvas.example.com/calendar.ics")
    app.session_state["active_page"] = "Study Planner"
    app.run()
    next(b for b in app.button if b.label == "Generate Study Plan").click().run()
    assert "daily_plan" in app.session_state
    app.button(key="nav_Focus Mode").click().run()
    service.sync_events([{
        "id": "synthetic",
        "title": "Practice lab",
        "description": "",
        "course": "TEST 101",
        "category": "Lab",
        "start_datetime": datetime.now(UTC).isoformat(),
        "all_day": False,
    }])
    app.button(key="nav_Study Planner").click().run()
    assert not app.exception
    assert "daily_plan" not in app.session_state
