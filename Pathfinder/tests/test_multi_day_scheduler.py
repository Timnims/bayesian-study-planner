# Pathfinder - Multi-Day Scheduler Tests

from copy import deepcopy
from datetime import date, datetime, time

import pytest

from services.assignment_service import AssignmentService
from services.multi_day_scheduler import (
    MultiDayScheduler,
    create_manual_availability,
    validate_schedule,
)
from services.settings_service import SettingsService


# Create fictional course concepts
@pytest.fixture
def concepts():

    return [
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


# Create a scheduler
@pytest.fixture
def scheduler():

    return MultiDayScheduler(
        timezone_name="America/Vancouver"
    )


# Create two days of manual availability
@pytest.fixture
def availability():

    return create_manual_availability(
        start_date=date(2026, 12, 3),
        end_date=date(2026, 12, 4),
        start_time=time(9, 0),
        end_time=time(17, 0),
        timezone_name="America/Vancouver",
    )


# Create isolated assignment data
@pytest.fixture
def assignment_service(tmp_path):

    settings = SettingsService(data_dir=tmp_path)

    settings.enable_canvas(
        "https://canvas.example.com/calendar.ics"
    )

    service = AssignmentService(data_dir=tmp_path)

    service.sync_events([
        {
            "id": "assignment-001",
            "title": "Assignment 4",
            "course": "COSC 111",
            "category": "Assignment",
            "description": "Programming assignment.",
            "start_datetime": "2026-12-03T23:59:00-07:00",
            "end_datetime": "2026-12-03T23:59:00-07:00",
            "all_day": False,
            "source": "Canvas",
        },
    ])

    service.set_manual_estimate(
        "assignment-001",
        270,
    )

    return service


# Generate a schedule without Canvas assignments
@pytest.fixture
def schedule(scheduler, concepts, availability):

    return scheduler.generate_schedule(
        course_code="COSC 111",
        concepts=concepts,
        exam_date=date(2026, 12, 5),
        current_stress="Low",
        availability=availability,
        daily_buffer_minutes=60,
    )


# Generate a schedule with Canvas assignments
@pytest.fixture
def homework_schedule(
    scheduler,
    concepts,
    availability,
    assignment_service,
):

    return scheduler.generate_schedule(
        course_code="COSC 111",
        concepts=concepts,
        exam_date=date(2026, 12, 5),
        current_stress="Low",
        availability=availability,
        assignment_service=assignment_service,
        daily_buffer_minutes=60,
    )


# Test creation of daily availability
def test_availability_days(availability):

    assert len(availability) == 2

    assert availability[0]["date"] == "2026-12-03"

    assert availability[1]["date"] == "2026-12-04"


# Test available minutes per day
def test_daily_availability(availability):

    assert all(
        day["total_available_minutes"] == 480
        for day in availability
    )


# Test the total scheduling availability
def test_total_availability(schedule):

    assert schedule["total_available_minutes"] == 960


# Test the number of scheduled days
def test_days_planned(schedule):

    assert schedule["days_planned"] == 2

    assert len(schedule["daily_plans"]) == 2


# Test scheduling without Canvas
def test_without_canvas(schedule):

    assert schedule["canvas_enabled"] is False

    assert schedule["total_homework_minutes"] == 0


# Test total study time for an unconstrained student
def test_unconstrained_study_time(schedule):

    assert schedule["total_study_minutes"] == 600


# Test reservation of daily break time
def test_reserved_breaks(schedule):

    assert schedule["total_buffer_minutes"] == 120


# Test that study sessions respect the exam date
def test_exam_deadline(schedule):

    exam_date = date.fromisoformat(
        schedule["exam_date"]
    )

    for event in schedule["events"]:

        end = datetime.fromisoformat(
            event["end"]
        )

        assert end.date() < exam_date


# Test that all events have positive durations
def test_positive_event_durations(schedule):

    for event in schedule["events"]:

        assert event["duration_minutes"] > 0

        start = datetime.fromisoformat(
            event["start"]
        )

        end = datetime.fromisoformat(
            event["end"]
        )

        assert end > start


# Test that event durations match their timestamps
def test_event_duration_accuracy(schedule):

    for event in schedule["events"]:

        start = datetime.fromisoformat(
            event["start"]
        )

        end = datetime.fromisoformat(
            event["end"]
        )

        minutes = (
            end.timestamp() - start.timestamp()
        ) / 60

        assert minutes == pytest.approx(
            event["duration_minutes"]
        )


# Test that scheduled activities do not overlap
def test_no_overlapping_events(schedule):

    events = sorted(
        schedule["events"],
        key=lambda event: datetime.fromisoformat(
            event["start"]
        ),
    )

    for index in range(1, len(events)):

        previous_end = datetime.fromisoformat(
            events[index - 1]["end"]
        )

        current_start = datetime.fromisoformat(
            events[index]["start"]
        )

        assert current_start >= previous_end


# Test that activities remain inside available hours
def test_events_within_availability(schedule):

    for event in schedule["events"]:

        start = datetime.fromisoformat(
            event["start"]
        )

        end = datetime.fromisoformat(
            event["end"]
        )

        assert start.time() >= time(9, 0)

        assert end.time() <= time(17, 0)


# Test complete time budget accounting
def test_time_budget_accounting(schedule):

    accounted_minutes = (
        schedule["total_homework_minutes"]
        + schedule["total_study_minutes"]
        + schedule["total_buffer_minutes"]
        + schedule["total_unused_minutes"]
    )

    assert accounted_minutes == (
        schedule["total_available_minutes"]
    )


# Test integration with Canvas assignments
def test_canvas_integration(homework_schedule):

    assert homework_schedule["canvas_enabled"] is True

    assert homework_schedule["total_homework_minutes"] == 270


# Test that homework reduces available study time
def test_homework_reduces_study(
    schedule,
    homework_schedule,
):

    assert (
        homework_schedule["total_study_minutes"]
        < schedule["total_study_minutes"]
    )


# Test the expected constrained study duration
def test_constrained_study_duration(homework_schedule):

    assert homework_schedule["total_study_minutes"] == 360


# Test that assignments are scheduled before their deadlines
def test_assignment_deadlines(homework_schedule):

    assignments = [
        event
        for event in homework_schedule["events"]
        if event["event_type"] == "Assignment"
    ]

    assert len(assignments) > 0

    for event in assignments:

        end = datetime.fromisoformat(
            event["end"]
        )

        deadline = datetime.fromisoformat(
            event["deadline"]
        )

        assert end <= deadline


# Test that all required homework is scheduled
def test_complete_homework_allocation(homework_schedule):

    assignment_minutes = sum(
        event["duration_minutes"]
        for event in homework_schedule["events"]
        if event["event_type"] == "Assignment"
    )

    assert assignment_minutes == 270

    assert homework_schedule["unscheduled_assignments"] == []


# Test missing workload estimate detection
def test_missing_estimates(
    scheduler,
    concepts,
    availability,
    assignment_service,
):

    assignment_service.sync_events([
        {
            "id": "assignment-002",
            "title": "Assignment 5",
            "course": "COSC 111",
            "category": "Assignment",
            "description": "",
            "start_datetime": "2026-12-04T23:59:00-07:00",
            "end_datetime": "2026-12-04T23:59:00-07:00",
            "all_day": False,
            "source": "Canvas",
        },
    ])

    result = scheduler.generate_schedule(
        course_code="COSC 111",
        concepts=concepts,
        exam_date=date(2026, 12, 5),
        current_stress="Low",
        availability=availability,
        assignment_service=assignment_service,
        daily_buffer_minutes=60,
    )

    assert len(result["unestimated_assignments"]) > 0

    assert result["ready_to_schedule"] is False


# Test detection of homework that cannot fit before its deadline
def test_unscheduled_homework(
    scheduler,
    concepts,
    availability,
    assignment_service,
):

    assignment_service.set_manual_estimate(
        "assignment-001",
        600,
    )

    result = scheduler.generate_schedule(
        course_code="COSC 111",
        concepts=concepts,
        exam_date=date(2026, 12, 5),
        current_stress="Low",
        availability=availability,
        assignment_service=assignment_service,
        daily_buffer_minutes=60,
    )

    assert len(result["unscheduled_assignments"]) > 0

    assert result["ready_to_schedule"] is False


# Test that scheduling respects gaps between calendar commitments
def test_fragmented_availability(
    scheduler,
    concepts,
    availability,
):

    first_day = availability[0]

    start, end = first_day["free_periods"][0]

    morning_end = start.replace(
        hour=12,
        minute=0,
    )

    afternoon_start = start.replace(
        hour=14,
        minute=0,
    )

    first_day["free_periods"] = [
        (start, morning_end),
        (afternoon_start, end),
    ]

    first_day["total_available_minutes"] = 360

    result = scheduler.generate_schedule(
        course_code="COSC 111",
        concepts=concepts,
        exam_date=date(2026, 12, 5),
        current_stress="Low",
        availability=availability,
        daily_buffer_minutes=60,
    )

    for event in result["events"]:

        event_start = datetime.fromisoformat(
            event["start"]
        )

        event_end = datetime.fromisoformat(
            event["end"]
        )

        if event_start.date() == date(2026, 12, 3):

            assert (
                event_end <= morning_end
                or event_start >= afternoon_start
            )


# Test that a valid schedule passes validation
def test_valid_schedule(homework_schedule):

    validate_schedule(homework_schedule)


# Test rejection of overlapping scheduled events
def test_invalid_overlapping_schedule(schedule):

    invalid = deepcopy(schedule)

    invalid["events"].append(
        deepcopy(invalid["events"][0])
    )

    with pytest.raises(ValueError):

        validate_schedule(invalid)


# Test that scheduling preserves the original concept data
def test_concepts_not_modified(
    scheduler,
    concepts,
    availability,
):

    original = deepcopy(concepts)

    scheduler.generate_schedule(
        course_code="COSC 111",
        concepts=concepts,
        exam_date=date(2026, 12, 5),
        current_stress="Low",
        availability=availability,
        daily_buffer_minutes=60,
    )

    assert concepts == original
