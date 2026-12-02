# Pathfinder - Workload Estimator Tests

import json
from copy import deepcopy
from unittest.mock import Mock

import pytest

from services.workload_estimator import WorkloadEstimator


# Create a fictional assignment
@pytest.fixture
def assignment():

    return {
        "id": "assignment-001",
        "title": "Assignment 4",
        "course": "COSC 111",
        "category": "Assignment",
        "description": (
            "Implement a banking application using "
            "functions, loops, and conditional statements."
        ),
        "manual_minutes": None,
        "ai_minutes": None,
        "manual_override": False,
        "worked_minutes": 0,
        "completed": False,
        "excluded": False,
        "active": True,
    }


# Create a mocked AI client
@pytest.fixture
def client():

    mock_client = Mock()

    mock_client.responses.create.return_value.output_text = (
        json.dumps({
            "estimated_minutes": 270,
            "minimum_minutes": 180,
            "maximum_minutes": 360,
            "confidence": "Medium",
            "reasoning": "The assignment requires implementation and testing.",
        })
    )

    return mock_client


# Create a workload estimator with a mocked client
@pytest.fixture
def estimator(client):

    return WorkloadEstimator(client=client)


# Test availability with a configured client
def test_ai_available(estimator):

    assert estimator.is_ai_available() is True


# Test operation without an API key
def test_ai_unavailable(monkeypatch):

    monkeypatch.delenv(
        "OPENAI_API_KEY",
        raising=False,
    )

    estimator = WorkloadEstimator()

    assert estimator.is_ai_available() is False


# Test extraction of explicit duration hints
@pytest.mark.parametrize(
    "title, expected_minutes",
    [
        ("Assignment 4 [[~10 hours]]", 600),
        ("Assignment 4 [[~2 hours]]", 120),
        ("Assignment 4 [[~30 minutes]]", 30),
    ],
)
def test_duration_hint(
    estimator,
    assignment,
    client,
    title,
    expected_minutes,
):

    assignment["title"] = title

    result = estimator.estimate_assignment(
        assignment,
        allow_external=False,
    )

    assert result["estimated_minutes"] == expected_minutes

    client.responses.create.assert_not_called()


# Test that external AI requests require consent
def test_consent_required(
    estimator,
    assignment,
    client,
):

    result = estimator.estimate_assignment(
        assignment,
        allow_external=False,
    )

    assert result["estimated_minutes"] is None

    client.responses.create.assert_not_called()


# Test manual fallback when no API key exists
def test_missing_api_key(
    assignment,
    monkeypatch,
):

    monkeypatch.delenv(
        "OPENAI_API_KEY",
        raising=False,
    )

    estimator = WorkloadEstimator()

    result = estimator.estimate_assignment(
        assignment,
        allow_external=True,
    )

    assert result["estimated_minutes"] is None


# Test that local duration hints take priority over AI
def test_local_estimate_priority(
    estimator,
    assignment,
    client,
):

    assignment["title"] = (
        "Assignment 4 [[~10 hours]]"
    )

    result = estimator.estimate_assignment(
        assignment,
        allow_external=True,
    )

    assert result["estimated_minutes"] == 600

    client.responses.create.assert_not_called()


# Test a successful mocked AI estimate
def test_ai_estimate(
    estimator,
    assignment,
    client,
):

    result = estimator.estimate_assignment(
        assignment,
        allow_external=True,
    )

    assert result["estimated_minutes"] == 270

    assert result["minimum_minutes"] == 180

    assert result["maximum_minutes"] == 360

    assert result["confidence"] == "Medium"

    client.responses.create.assert_called_once()


# Test rejection of invalid AI workload estimates
def test_invalid_ai_estimate(
    estimator,
    assignment,
    client,
):

    client.responses.create.return_value.output_text = (
        json.dumps({
            "estimated_minutes": -60,
            "minimum_minutes": -120,
            "maximum_minutes": 180,
            "confidence": "High",
            "reasoning": "Invalid estimate.",
        })
    )

    result = estimator.estimate_assignment(
        assignment,
        allow_external=True,
    )

    assert result["estimated_minutes"] is None


# Test rejection of inconsistent estimation ranges
def test_invalid_estimation_range(
    estimator,
    assignment,
    client,
):

    client.responses.create.return_value.output_text = (
        json.dumps({
            "estimated_minutes": 270,
            "minimum_minutes": 360,
            "maximum_minutes": 180,
            "confidence": "Medium",
            "reasoning": "Invalid estimation range.",
        })
    )

    result = estimator.estimate_assignment(
        assignment,
        allow_external=True,
    )

    assert result["estimated_minutes"] is None


# Test that estimation preserves original assignment data
def test_assignment_not_modified(
    estimator,
    assignment,
):

    original = deepcopy(assignment)

    estimator.estimate_assignment(
        assignment,
        allow_external=True,
    )

    assert assignment == original
