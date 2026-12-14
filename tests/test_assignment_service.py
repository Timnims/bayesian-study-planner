# Pathfinder - Assignment Service Tests

from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

from services.assignment_service import AssignmentService
from services.settings_service import SettingsService


# Create an isolated assignment service
@pytest.fixture
def service(tmp_path):

    settings = SettingsService(data_dir=tmp_path)

    settings.enable_canvas(
        "https://canvas.example.com/calendar.ics"
    )

    return AssignmentService(data_dir=tmp_path)


# Create fictional Canvas events
@pytest.fixture
def events():

    return [
        {
            "id": "assignment-001",
            "title": "Assignment 4",
            "course": "COSC 111",
            "category": "Assignment",
            "description": "Complete the programming assignment.",
            "start_datetime": "2026-12-03T23:59:00-07:00",
            "end_datetime": "2026-12-03T23:59:00-07:00",
            "all_day": False,
            "source": "Canvas",
        },
        {
            "id": "lab-001",
            "title": "Lab 8",
            "course": "COSC 111",
            "category": "Lab",
            "description": "Complete the programming lab.",
            "start_datetime": "2026-12-04T00:00:00-07:00",
            "end_datetime": "2026-12-05T00:00:00-07:00",
            "all_day": True,
            "source": "Canvas",
        },
        {
            "id": "exam-001",
            "title": "Final Exam",
            "course": "COSC 111",
            "category": "Exam",
            "description": "",
            "start_datetime": "2026-12-07T10:00:00-07:00",
            "end_datetime": "2026-12-07T12:00:00-07:00",
            "all_day": False,
            "source": "Canvas",
        },
    ]


# Create a service containing imported assignments
@pytest.fixture
def populated_service(service, events):

    service.sync_events(events)

    return service


# Test loading an empty assignment collection
def test_empty_assignments(service):

    assert service.load_assignments() == []


# Test importing assignments from Canvas
def test_import_assignments(service, events):

    result = service.sync_events(events)

    assert result["imported"] == 2

    assert len(service.load_assignments()) == 2


# Test that exams are not imported as assignments
def test_ignore_exams(populated_service):

    assignments = populated_service.load_assignments()

    assert not any(
        assignment["category"] == "Exam"
        for assignment in assignments
    )


# Test that repeated synchronization does not duplicate assignments
def test_duplicate_prevention(populated_service, events):

    populated_service.sync_events(events)

    assert len(
        populated_service.load_assignments()
    ) == 2


# Test retrieving a specific assignment
def test_get_assignment(populated_service):

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    assert assignment["title"] == "Assignment 4"

    assert assignment["course"] == "COSC 111"


# Test default assignment state
def test_default_assignment_state(populated_service):

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    assert assignment["manual_minutes"] is None

    assert assignment["ai_minutes"] is None

    assert assignment["worked_minutes"] == 0

    assert assignment["completed"] is False

    assert assignment["excluded"] is False

    assert assignment["active"] is True


# Test setting a manual workload estimate
def test_manual_estimate(populated_service):

    populated_service.set_manual_estimate(
        "assignment-001",
        360,
    )

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    assert populated_service.get_estimate(
        assignment,
        mode="manual",
    ) == 360


# Test setting an automatic estimate without an AI request
def test_automatic_estimate(populated_service):

    populated_service.set_ai_estimate(
        "assignment-001",
        270,
    )

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    assert populated_service.get_estimate(
        assignment,
        mode="ai",
    ) == 270


# Test that manual overrides take precedence
def test_manual_override(populated_service):

    populated_service.set_ai_estimate(
        "assignment-001",
        270,
    )

    populated_service.set_manual_estimate(
        "assignment-001",
        360,
        override_ai=True,
    )

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    assert populated_service.get_estimate(
        assignment,
        mode="ai",
    ) == 360


# Test fallback to a manual estimate
def test_manual_estimate_fallback(populated_service):

    populated_service.set_manual_estimate(
        "assignment-001",
        360,
        override_ai=False,
    )

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    assert populated_service.get_estimate(
        assignment,
        mode="ai",
    ) == 360


# Test rejection of negative workload estimates
def test_negative_estimate(populated_service):

    with pytest.raises(ValueError):

        populated_service.set_manual_estimate(
            "assignment-001",
            -60,
        )


# Test recording assignment progress
def test_record_work(populated_service):

    populated_service.record_work(
        "assignment-001",
        60,
    )

    populated_service.record_work(
        "assignment-001",
        30,
    )

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    assert assignment["worked_minutes"] == 90


# Test remaining workload calculation
def test_remaining_workload(populated_service):

    populated_service.set_manual_estimate(
        "assignment-001",
        360,
    )

    populated_service.record_work(
        "assignment-001",
        60,
    )

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    assert populated_service.get_remaining_minutes(
        assignment,
        mode="manual",
    ) == 300


# Test that remaining workload cannot become negative
def test_workload_lower_bound(populated_service):

    populated_service.set_manual_estimate(
        "assignment-001",
        60,
    )

    populated_service.record_work(
        "assignment-001",
        90,
    )

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    assert populated_service.get_remaining_minutes(
        assignment,
        mode="manual",
    ) == 0


# Test assignment completion
def test_mark_completed(populated_service):

    populated_service.mark_completed(
        "assignment-001",
        True,
    )

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    assert assignment["completed"] is True

    assert populated_service.get_remaining_minutes(
        assignment,
        mode="manual",
    ) == 0


# Test reopening a completed assignment
def test_mark_incomplete(populated_service):

    populated_service.mark_completed(
        "assignment-001",
        True,
    )

    populated_service.mark_completed(
        "assignment-001",
        False,
    )

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    assert assignment["completed"] is False


# Test exclusion from study planning
def test_exclude_assignment(populated_service):

    populated_service.set_excluded(
        "assignment-001",
        True,
    )

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    assert assignment["excluded"] is True

    assert populated_service.get_remaining_minutes(
        assignment,
        mode="manual",
    ) == 0


# Test restoring an excluded assignment
def test_include_assignment(populated_service):

    populated_service.set_excluded(
        "assignment-001",
        True,
    )

    populated_service.set_excluded(
        "assignment-001",
        False,
    )

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    assert assignment["excluded"] is False


# Test that synchronization preserves local progress
def test_preserve_progress(populated_service, events):

    populated_service.set_manual_estimate(
        "assignment-001",
        360,
    )

    populated_service.record_work(
        "assignment-001",
        60,
    )

    populated_service.sync_events(events)

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    assert assignment["manual_minutes"] == 360

    assert assignment["worked_minutes"] == 60


# Test updating assignment deadlines from Canvas
def test_update_deadline(populated_service, events):

    updated_events = deepcopy(events)

    updated_events[0]["start_datetime"] = (
        "2026-12-06T23:59:00-07:00"
    )

    populated_service.sync_events(updated_events)

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    deadline = datetime.fromisoformat(
        assignment["due_datetime"]
    )

    assert deadline.date() == date(2026, 12, 6)


# Test that removed Canvas assignments become inactive
def test_removed_assignments(populated_service, events):

    populated_service.sync_events(
        events[1:]
    )

    assignment = populated_service.get_assignment(
        "assignment-001"
    )

    assert assignment["active"] is False

    assert populated_service.get_remaining_minutes(
        assignment,
        mode="manual",
    ) == 0


# Test that all-day deadlines use the end of the day
def test_all_day_deadline(populated_service):

    assignment = populated_service.get_assignment(
        "lab-001"
    )

    deadline = datetime.fromisoformat(
        assignment["due_datetime"]
    )

    assert deadline.date() == date(2026, 12, 4)

    assert deadline.hour == 23

    assert deadline.minute == 59


# Test total remaining assignment workload
def test_total_workload(populated_service):

    populated_service.set_manual_estimate(
        "assignment-001",
        360,
    )

    populated_service.set_manual_estimate(
        "lab-001",
        120,
    )

    populated_service.record_work(
        "assignment-001",
        60,
    )

    workload = populated_service.get_workload(
        mode="manual",
    )

    assert workload["total_minutes"] == 420

    assert workload["total_hours"] == pytest.approx(7.0)


# Test identification of missing workload estimates
def test_missing_estimates(populated_service):

    workload = populated_service.get_workload(
        mode="manual",
    )

    assert len(
        workload["unestimated_assignments"]
    ) == 2


# Test that completed assignments do not contribute workload
def test_completed_workload(populated_service):

    populated_service.set_manual_estimate(
        "assignment-001",
        360,
    )

    populated_service.mark_completed(
        "assignment-001",
        True,
    )

    workload = populated_service.get_workload(
        mode="manual",
    )

    assert workload["total_minutes"] == 0

    assert workload["assignment_count"] == 1


# Test that workload estimates persist between launches
def test_assignment_persistence(populated_service, tmp_path):

    populated_service.set_manual_estimate(
        "assignment-001",
        360,
    )

    new_service = AssignmentService(
        data_dir=tmp_path
    )

    assignment = new_service.get_assignment(
        "assignment-001"
    )

    assert assignment["manual_minutes"] == 360


@pytest.mark.parametrize("field", ["completed", "excluded"])
def test_bulk_status_round_trip(populated_service, events, field, monkeypatch):
    """Bulk changes preserve estimates, progress and status through Canvas sync."""

    service = populated_service
    service.set_manual_estimate("assignment-001", 90)
    service.record_work("assignment-001", 30)
    service.set_ai_estimate("lab-001", 45)
    before = service.load_assignments()
    save = Mock(wraps=service.save_assignments)
    monkeypatch.setattr(service, "save_assignments", save)
    ids = ["assignment-001", "lab-001", "lab-001"]
    assert service.bulk_update_status(ids, field, True) == 2
    assert service.bulk_update_status(ids, field, True) == 0
    save.assert_called_once()
    service.sync_events(events)
    assert service.get_workload()["assignment_count"] == 0
    assert service.bulk_update_status(ids, field, False) == 2
    assert service.load_assignments() == before
    assert service.get_workload(mode="ai")["total_minutes"] == 105


@pytest.mark.parametrize("ids, field, value", [
    ([], "completed", True),
    ("lab-001", "completed", True),
    (["lab-001"], "manual_override", True),
    (["lab-001"], "excluded", 1),
    (["lab-001", "unknown"], "completed", True),
    (["lab-001", "assignment-001"], "excluded", True),
])
def test_invalid_bulk_selection(populated_service, events, ids, field, value):
    """Reject an invalid batch before changing even one active record."""

    service = populated_service
    service.sync_events(events[1:])
    before = service.load_assignments()
    with pytest.raises(ValueError):
        service.bulk_update_status(ids, field, value)
    assert service.load_assignments() == before


def test_bulk_preserves_other_status(populated_service):
    """Completion and exclusion remain independent like the individual controls."""

    service = populated_service
    service.set_excluded("lab-001")
    service.bulk_update_status(["lab-001"], "completed", True)
    assert service.get_assignment("lab-001")["excluded"]
    assert not service.get_assignment("assignment-001")["completed"]
    service.bulk_update_status(["lab-001"], "excluded", False)
    assert service.get_assignment("lab-001")["completed"]


@pytest.fixture
def bulk_app(service, events, monkeypatch):
    """Open the Assignments page with synthetic deadlines and isolated storage."""

    now = datetime.now(timezone.utc)
    upcoming = (now + timedelta(days=3)).isoformat()
    overdue = (now - timedelta(days=3)).isoformat()
    service.sync_events([
        dict(events[0], start_datetime=upcoming),
        dict(events[1], start_datetime=upcoming, course="MATH 100"),
        dict(events[0], id="past", start_datetime=overdue),
    ])
    monkeypatch.setattr("services.assignment_service.AssignmentService", lambda: service)
    monkeypatch.setattr("services.data_service.DataService", lambda: service.data_service)
    monkeypatch.setattr(
        "services.settings_service.SettingsService", lambda: service.settings_service
    )
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"),
        default_timeout=20,
    )
    app.session_state["active_page"] = "Assignments"
    app.run()
    assert not app.exception
    app.toggle(key="bulk_edit").set_value(True).run()
    assert not app.exception
    return app


def click_action(app, label):
    """Click a visible bulk control and check that the page rerenders."""

    next(button for button in app.button if button.label == label).click().run()
    assert not app.exception


@pytest.mark.parametrize("action, destination, undo", [
    ("Mark Complete", "Completed", "Mark Incomplete"),
    ("Exclude from Planner", "Excluded", "Include in Planner"),
])
def test_bulk_actions(bulk_app, service, action, destination, undo):
    """Select all upcoming items, check the count, then restore them."""

    app = bulk_app
    assert app.metric[0].value == "3"
    assert next(button for button in app.button if button.label == action).disabled
    click_action(app, "Select All")
    assert sum(row.value for row in app.checkbox) == 2
    click_action(app, action)
    assert app.metric[0].value == "1"
    assert service.get_pending_assignments()[0]["id"] == "past"
    assert any("2 assignments" in item.value for item in app.success)
    app.selectbox(key="assignment_filter").select(destination).run()
    assert not any(row.value for row in app.checkbox)
    click_action(app, "Select All")
    click_action(app, undo)
    assert app.metric[0].value == "3"


def test_bulk_selection_scope(bulk_app, service):
    """Prevent selections leaking across course, status and editor changes."""

    app = bulk_app
    click_action(app, "Select All")
    app.selectbox(key="bulk_course").select("MATH 100").run()
    assert len(app.checkbox) == 1
    assert not app.checkbox[0].value
    click_action(app, "Select All")
    click_action(app, "Clear")
    assert not app.checkbox[0].value
    app.checkbox[0].check().run()
    click_action(app, "Mark Complete")
    assert service.get_assignment("lab-001")["completed"]
    assert not service.get_assignment("assignment-001")["completed"]
    app.selectbox(key="assignment_filter").select("Overdue").run()
    click_action(app, "Select All")
    app.toggle(key="bulk_edit").set_value(False).run()
    assert not app.exception
    assert app.button(key="complete_past")
    app.toggle(key="bulk_edit").set_value(True).run()
    assert not app.checkbox[0].value


def test_bulk_last_course_item(bulk_app, service):
    """An emptied course filter cannot pass a selection to the next course."""

    app = bulk_app
    app.selectbox(key="bulk_course").select("MATH 100").run()
    click_action(app, "Select All")
    click_action(app, "Exclude from Planner")
    assert not any(row.value for row in app.checkbox)
    assert app.button(key="bulk_completed_True").disabled
    assert service.get_assignment("lab-001")["excluded"]
    assert not service.get_assignment("assignment-001")["excluded"]


def test_bulk_failed_save(bulk_app, service, monkeypatch):
    """Keep the selection available after a failed write without exposing details."""

    app = bulk_app
    before = service.load_assignments()
    monkeypatch.setattr(service, "save_assignments", Mock(side_effect=OSError("private")))
    click_action(app, "Select All")
    click_action(app, "Mark Complete")
    assert service.load_assignments() == before
    assert all(row.value for row in app.checkbox)
    assert "Could not update" in app.error[0].value
    assert "private" not in app.error[0].value


def test_bulk_single_row(bulk_app, service):
    """Apply an action to one checkbox even when several rows are displayed."""

    app = bulk_app
    app.checkbox(key="bulk_assignment_assignment-001").check().run()
    click_action(app, "Mark Complete")
    assert service.get_assignment("assignment-001")["completed"]
    assert not service.get_assignment("lab-001")["completed"]
    assert app.metric[0].value == "2"
    assert not app.checkbox[0].value
    assert any("Marked 1 assignment complete." in item.value for item in app.success)
