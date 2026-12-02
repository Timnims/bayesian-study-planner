# Pathfinder - Study Planner Tests

from copy import deepcopy

import pytest

from services.study_planner import (
    StudyPlanner,
    allocate_study_time,
    build_evidence,
    calculate_overall_mastery,
    classify_days,
    classify_mastery,
    validate_concepts,
)


# Create fictional course concepts
@pytest.fixture
def concepts():

    return [
        {
            "name": "Variables and Data Types",
            "difficulty": "Easy",
            "mastery": 80,
        },
        {
            "name": "Conditionals and Loops",
            "difficulty": "Hard",
            "mastery": 60,
        },
        {
            "name": "Functions and Methods",
            "difficulty": "Hard",
            "mastery": 50,
        },
    ]


# Create a study planner
@pytest.fixture
def planner():

    return StudyPlanner()


# Test mastery classification boundaries
@pytest.mark.parametrize(
    "mastery, expected",
    [
        (0, "Low"),
        (39, "Low"),
        (40, "Medium"),
        (74, "Medium"),
        (75, "High"),
        (100, "High"),
    ],
)
def test_mastery_classification(mastery, expected):

    assert classify_mastery(mastery) == expected


# Test exam urgency classification boundaries
@pytest.mark.parametrize(
    "days, expected",
    [
        (1, "Urgent"),
        (2, "Urgent"),
        (3, "Soon"),
        (7, "Soon"),
        (8, "Far"),
    ],
)
def test_days_classification(days, expected):

    assert classify_days(days) == expected


# Test average concept mastery
def test_overall_mastery(concepts):

    mastery = calculate_overall_mastery(concepts)

    assert mastery == pytest.approx(
        (80 + 60 + 50) / 3
    )


# Test conversion into Bayesian evidence
def test_build_evidence(concepts):

    evidence = build_evidence(
        concepts,
        4,
        "Medium",
    )

    assert evidence == {
        "Concept1Difficulty": "Easy",
        "Concept2Difficulty": "Hard",
        "Concept3Difficulty": "Hard",
        "Mastery": "Medium",
        "DaysRemaining": "Soon",
        "CurrentStress": "Medium",
    }


# Test that an incorrect number of concepts is rejected
def test_invalid_concept_count(concepts):

    concepts.pop()

    with pytest.raises(ValueError):

        validate_concepts(concepts)


# Test that duplicate concept names are rejected
def test_duplicate_concepts(concepts):

    concepts[1]["name"] = concepts[0]["name"]

    with pytest.raises(ValueError):

        validate_concepts(concepts)


# Test that invalid mastery values are rejected
def test_invalid_mastery(concepts):

    concepts[0]["mastery"] = 110

    with pytest.raises(ValueError):

        validate_concepts(concepts)


# Test that the allocated study time matches the budget
def test_study_time_allocation(concepts):

    blocks = allocate_study_time(
        concepts,
        300,
    )

    total = sum(
        block["duration_minutes"]
        for block in blocks
    )

    assert total == 300

    assert all(
        block["duration_minutes"] % 15 == 0
        for block in blocks
    )


# Test that weaker and harder concepts receive priority
def test_concept_priorities(concepts):

    blocks = allocate_study_time(
        concepts,
        300,
    )

    priorities = {
        block["concept"]: block["priority"]
        for block in blocks
    }

    assert priorities[
        "Variables and Data Types"
    ] == pytest.approx(20)

    assert priorities[
        "Conditionals and Loops"
    ] == pytest.approx(60)

    assert priorities[
        "Functions and Methods"
    ] == pytest.approx(75)

    assert blocks[0]["concept"] == "Functions and Methods"

    durations = {
        block["concept"]: block["duration_minutes"]
        for block in blocks
    }

    assert (
        durations["Functions and Methods"]
        > durations["Variables and Data Types"]
    )


# Test allocation when no study time is available
def test_zero_study_time(concepts):

    blocks = allocate_study_time(
        concepts,
        0,
    )

    assert blocks == []


# Test allocation when every concept is fully mastered
def test_fully_mastered_concepts(concepts):

    for concept in concepts:

        concept["mastery"] = 100

    blocks = allocate_study_time(
        concepts,
        45,
    )

    assert len(blocks) == 3

    assert all(
        block["duration_minutes"] == 15
        for block in blocks
    )


# Test that planning does not modify the original concepts
def test_concepts_not_modified(concepts):

    original = deepcopy(concepts)

    allocate_study_time(
        concepts,
        300,
    )

    assert concepts == original


# Test a complete study plan for an average student
def test_generate_review_plan(planner, concepts):

    plan = planner.generate_plan(
        course_code="COSC 111",
        concepts=concepts,
        days_remaining=4,
        current_stress="Medium",
    )

    assert plan["course_code"] == "COSC 111"

    assert plan["overall_mastery"] == pytest.approx(
        63.333333
    )

    assert (
        plan["analysis"]["recommended_action"]["action"]
        == "Review"
    )

    assert plan["total_minutes"] == 60

    assert sum(
        block["duration_minutes"]
        for block in plan["study_blocks"]
    ) == 60


# Test a rest recommendation for a highly stressed student
def test_generate_rest_plan(planner, concepts):

    concepts[0]["mastery"] = 95
    concepts[1]["mastery"] = 90
    concepts[2]["mastery"] = 85

    plan = planner.generate_plan(
        course_code="COSC 111",
        concepts=concepts,
        days_remaining=3,
        current_stress="High",
    )

    assert (
        plan["analysis"]["recommended_action"]["action"]
        == "Rest"
    )

    assert plan["total_minutes"] == 0

    assert plan["study_blocks"] == []
