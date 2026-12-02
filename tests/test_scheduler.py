# Pathfinder - Workload-Aware Scheduler Tests

import pytest

from model.utility import StudyDecisionEngine
from services.scheduler import (
    WorkloadAwarePlanner,
    calculate_available_study_time,
    select_feasible_action,
)
from services.study_planner import build_evidence


# Create a fictional struggling student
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


# Create a workload-aware planner
@pytest.fixture
def planner():

    return WorkloadAwarePlanner()


# Generate Bayesian action predictions
@pytest.fixture
def actions(concepts):

    evidence = build_evidence(
        concepts,
        2,
        "Low",
    )

    engine = StudyDecisionEngine()

    return engine.evaluate_actions(evidence)


# Test available study time calculations
@pytest.mark.parametrize(
    "available, homework, buffer, expected",
    [
        (480, 270, 60, 150),
        (480, 0, 60, 420),
        (60, 60, 0, 0),
        (60, 120, 30, 0),
    ],
)
def test_available_study_time(
    available,
    homework,
    buffer,
    expected,
):

    result = calculate_available_study_time(
        available,
        homework,
        buffer,
    )

    assert result == expected


# Test that actions respect available time
@pytest.mark.parametrize(
    "available_minutes, expected_action",
    [
        (300, "Intensive"),
        (299, "Review"),
        (60, "Review"),
        (59, "Rest"),
    ],
)
def test_feasible_action(
    actions,
    available_minutes,
    expected_action,
):

    selected = select_feasible_action(
        actions,
        available_minutes,
    )

    assert selected["action"] == expected_action


# Test an unconstrained intensive study recommendation
def test_unconstrained_plan(planner, concepts):

    plan = planner.generate_plan(
        course_code="COSC 111",
        concepts=concepts,
        days_remaining=2,
        current_stress="Low",
        available_minutes=480,
        homework_minutes=0,
        buffer_minutes=60,
    )

    assert (
        plan["analysis"]["recommended_action"]["action"]
        == "Intensive"
    )

    assert plan["total_minutes"] == 300

    assert plan["constrained"] is False


# Test that homework can change the recommended action
def test_homework_constrained_plan(planner, concepts):

    plan = planner.generate_plan(
        course_code="COSC 111",
        concepts=concepts,
        days_remaining=2,
        current_stress="Low",
        available_minutes=480,
        homework_minutes=270,
        buffer_minutes=60,
    )

    assert (
        plan["analysis"]["unconstrained_recommendation"]["action"]
        == "Intensive"
    )

    assert (
        plan["analysis"]["recommended_action"]["action"]
        == "Review"
    )

    assert plan["total_minutes"] == 60

    assert plan["constrained"] is True


# Test that insufficient time results in no exam study
def test_insufficient_study_time(planner, concepts):

    plan = planner.generate_plan(
        course_code="COSC 111",
        concepts=concepts,
        days_remaining=2,
        current_stress="Low",
        available_minutes=120,
        homework_minutes=90,
        buffer_minutes=30,
    )

    assert (
        plan["analysis"]["recommended_action"]["action"]
        == "Rest"
    )

    assert plan["total_minutes"] == 0

    assert plan["study_blocks"] == []


# Test complete time budget accounting
def test_time_budget(planner, concepts):

    plan = planner.generate_plan(
        course_code="COSC 111",
        concepts=concepts,
        days_remaining=2,
        current_stress="Low",
        available_minutes=480,
        homework_minutes=270,
        buffer_minutes=60,
    )

    budget = plan["time_budget"]

    assert budget["available_minutes"] == 480

    assert budget["homework_minutes"] == 270

    assert budget["buffer_minutes"] == 60

    assert budget["remaining_study_minutes"] == 150

    assert budget["scheduled_study_minutes"] == 60

    assert budget["unused_minutes"] == 90

    assert budget["overflow_minutes"] == 0


# Test detection of excessive workload
def test_workload_overflow(planner, concepts):

    plan = planner.generate_plan(
        course_code="COSC 111",
        concepts=concepts,
        days_remaining=2,
        current_stress="Low",
        available_minutes=120,
        homework_minutes=180,
        buffer_minutes=30,
    )

    budget = plan["time_budget"]

    assert budget["remaining_study_minutes"] == 0

    assert budget["overflow_minutes"] == 90

    assert plan["total_minutes"] == 0

    assert len(plan["warnings"]) > 0


# Test detection of incomplete workload information
def test_missing_workload_estimates(planner, concepts):

    plan = planner.generate_plan(
        course_code="COSC 111",
        concepts=concepts,
        days_remaining=2,
        current_stress="Low",
        available_minutes=480,
        homework_minutes=120,
        buffer_minutes=60,
        unestimated_assignments=[
            "Assignment 4",
            "Lab 8",
        ],
    )

    assert len(plan["unestimated_assignments"]) == 2

    assert len(plan["warnings"]) > 0

    assert plan["ready_to_schedule"] is False
