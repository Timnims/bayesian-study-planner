# Pathfinder - Assignment Service Tests

from copy import deepcopy
from datetime import date, datetime

import pytest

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
