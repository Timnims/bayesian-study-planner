# Pathfinder - End-to-End Integration Tests

from datetime import UTC, datetime, time, timedelta
from unittest.mock import Mock

import pytest
from googleapiclient.errors import HttpError
from httplib2 import Response

from services.assignment_service import AssignmentService
from services.calendar_service import (
    GoogleCalendarService,
    publish_schedule,
)
from services.canvas_service import CanvasService
from services.multi_day_scheduler import (
    MultiDayScheduler,
    create_google_availability,
    validate_schedule,
)
from services.scheduler import WorkloadAwarePlanner
from services.settings_service import SettingsService


# Initialize an isolated Pathfinder environment
@pytest.fixture
def environment(tmp_path):

    start_date = datetime.now(UTC).date() + timedelta(days=1)

    end_date = start_date + timedelta(days=1)

    exam_date = end_date + timedelta(days=1)

    settings = SettingsService(data_dir=tmp_path)

    settings.enable_canvas(
        "https://canvas.example.com/calendar.ics"
    )

    settings.set_timezone("UTC")

    assignments = AssignmentService(data_dir=tmp_path)

    # Create fictional Canvas calendar data
    deadline = start_date.strftime("%Y%m%d") + "T235900Z"

    calendar_data = (
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "PRODID:-//Pathfinder Integration Tests//EN\r\n"
        "BEGIN:VEVENT\r\n"
        "UID:assignment-001\r\n"
        f"DTSTAMP:{deadline}\r\n"
        f"DTSTART:{deadline}\r\n"
        "SUMMARY:Assignment 4 [COSC 111]\r\n"
        "DESCRIPTION:Complete the programming assignment.\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    ).encode()

    # Import Canvas assignments
    canvas = CanvasService(timezone="UTC")

    events = canvas.parse_calendar(calendar_data)

    assignments.sync_events(events)

    # Enter a manual workload estimate
    assignments.set_manual_estimate(
        "assignment-001",
        120,
    )

    # Create a fictional student profile
    concepts = [
        {
            "name": "Variables and Data Types",
            "difficulty": "Easy",
            "mastery": 45,
        },
        {
            "name": "Conditionals and Loops",
            "difficulty": "Hard",
            "mastery": 25,
        },
        {
            "name": "Functions and Methods",
            "difficulty": "Hard",
            "mastery": 15,
        },
    ]

    # Create an existing two-hour calendar commitment
    busy_start = datetime.combine(
        start_date,
        time(12, 0),
        tzinfo=UTC,
    )

    busy_end = datetime.combine(
        start_date,
        time(14, 0),
        tzinfo=UTC,
    )

    mock_service = Mock()

    # Simulate Google Calendar FreeBusy responses
    def freebusy_query(body):

        calendars = {}

        for item in body["items"]:

            identifier = item["id"]

            calendars[identifier] = {
                "busy": [
                    {
                        "start": busy_start.isoformat(),
                        "end": busy_end.isoformat(),
                    }
                ] if identifier == "primary" else []
            }

        request = Mock()

        request.execute.return_value = {
            "calendars": calendars
        }

        return request

    mock_service.freebusy.return_value.query.side_effect = (
        freebusy_query
    )

    # Mock dedicated calendar creation
    mock_service.calendarList.return_value.list.return_value.execute.return_value = {
        "items": []
    }

    mock_service.calendars.return_value.insert.return_value.execute.return_value = {
        "id": "demo-pathfinder-calendar"
    }

    # Simulate events that have not yet been published
    mock_service.events.return_value.get.return_value.execute.side_effect = HttpError(
        Response({"status": "404"}),
        b'{"error":{"message":"Not Found"}}',
    )

    calendar = GoogleCalendarService(
        service=mock_service
    )

    return {
        "settings": settings,
        "assignments": assignments,
        "concepts": concepts,
        "calendar": calendar,
        "start_date": start_date,
        "end_date": end_date,
        "exam_date": exam_date,
        "busy_start": busy_start,
        "busy_end": busy_end,
    }


# Generate a complete calendar-aware schedule
@pytest.fixture
def schedule(environment):

    availability = create_google_availability(
        calendar_service=environment["calendar"],
        start_date=environment["start_date"],
        end_date=environment["end_date"],
        calendar_ids=["primary"],
        start_time=time(9, 0),
        end_time=time(17, 0),
        timezone_name="UTC",
    )

    scheduler = MultiDayScheduler(
        timezone_name="UTC"
    )

    return scheduler.generate_schedule(
        course_code="COSC 111",
        concepts=environment["concepts"],
        exam_date=environment["exam_date"],
        current_stress="Low",
        availability=availability,
        assignment_service=environment["assignments"],
        daily_buffer_minutes=60,
    )


# Test Canvas import and assignment workload integration
def test_canvas_workload_integration(environment):

    assignments = environment["assignments"]

    imported = assignments.load_assignments()

    assert len(imported) == 1

    assert imported[0]["id"] == "assignment-001"

    workload = assignments.get_workload(
        mode="manual"
    )

    assert workload["total_minutes"] == 120

    assert workload["unestimated_assignments"] == []


# Test Google Calendar availability integration
def test_google_availability_integration(environment):

    availability = create_google_availability(
        calendar_service=environment["calendar"],
        start_date=environment["start_date"],
        end_date=environment["end_date"],
        calendar_ids=["primary"],
        start_time=time(9, 0),
        end_time=time(17, 0),
        timezone_name="UTC",
    )

    assert len(availability) == 2

    assert availability[0]["total_available_minutes"] == 360

    assert availability[1]["total_available_minutes"] == 480


# Test that imported homework changes Bayesian recommendations
def test_workload_decision_integration(environment):

    planner = WorkloadAwarePlanner()

    plan = planner.generate_from_assignments(
        course_code="COSC 111",
        concepts=environment["concepts"],
        days_remaining=2,
        current_stress="Low",
        available_minutes=360,
        assignment_service=environment["assignments"],
        buffer_minutes=60,
        on_date=environment["start_date"],
    )

    assert (
        plan["analysis"]["unconstrained_recommendation"]["action"]
        == "Intensive"
    )

    assert (
        plan["analysis"]["recommended_action"]["action"]
        == "Review"
    )

    assert plan["time_budget"]["homework_minutes"] == 120

    assert plan["total_minutes"] == 60

    assert plan["constrained"] is True


# Test complete multi-day schedule accounting
def test_complete_schedule(schedule):

    assert schedule["ready_to_schedule"] is True

    assert schedule["total_available_minutes"] == 840

    assert schedule["total_homework_minutes"] == 120

    assert schedule["total_study_minutes"] == 360

    assert schedule["total_buffer_minutes"] == 120

    assert schedule["total_unused_minutes"] == 240

    assert schedule["unscheduled_assignments"] == []

    assert schedule["unestimated_assignments"] == []

    validate_schedule(schedule)


# Test that the complete schedule respects all commitments
def test_schedule_constraints(environment, schedule):

    busy_start = environment["busy_start"]

    busy_end = environment["busy_end"]

    for event in schedule["events"]:

        start = datetime.fromisoformat(event["start"])

        end = datetime.fromisoformat(event["end"])

        # Activities must not overlap existing commitments
        assert end <= busy_start or start >= busy_end

        # Activities must occur before the exam
        assert end.date() < environment["exam_date"]

        # Homework must respect its deadline
        if event["event_type"] == "Assignment":

            deadline = datetime.fromisoformat(
                event["deadline"]
            )

            assert end <= deadline


# Test publishing a schedule generated by the real planner
def test_end_to_end_publishing(environment, schedule):

    calendar = environment["calendar"]

    result = publish_schedule(
        calendar_service=calendar,
        schedule=schedule,
        approved=True,
    )

    assert result["success"] is True

    assert result["created"] == len(schedule["events"])

    assert result["failed"] == 0

    assert result["skipped"] == 0

    service = calendar.get_service()

    assert (
        service.events.return_value.insert.call_count
        == len(schedule["events"])
    )

    # Verify that events are inserted only into Pathfinder
    for call in service.events.return_value.insert.call_args_list:

        assert call.kwargs["calendarId"] == (
            "demo-pathfinder-calendar"
        )

    service.events.return_value.delete.assert_not_called()

    service.events.return_value.update.assert_not_called()


# Test that Pathfinder remains functional without Canvas
def test_optional_canvas(environment):

    environment["settings"].disable_canvas()

    planner = WorkloadAwarePlanner()

    plan = planner.generate_from_assignments(
        course_code="COSC 111",
        concepts=environment["concepts"],
        days_remaining=2,
        current_stress="Low",
        available_minutes=480,
        assignment_service=environment["assignments"],
        buffer_minutes=60,
        on_date=environment["start_date"],
    )

    assert plan["canvas_enabled"] is False

    assert plan["time_budget"]["homework_minutes"] == 0

    assert (
        plan["analysis"]["recommended_action"]["action"]
        == "Intensive"
    )
