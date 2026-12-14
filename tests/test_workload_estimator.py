# Pathfinder - Workload Estimator Tests

import json
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock

import httpx2
import pytest
from google import genai
from google.genai import errors

from streamlit.testing.v1 import AppTest

from services.assignment_service import AssignmentService
from services.settings_service import DEFAULT_SETTINGS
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

    mock_client.models.generate_content.return_value.text = (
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
        "GEMINI_API_KEY",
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

    client.models.generate_content.assert_not_called()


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

    client.models.generate_content.assert_not_called()


# Test manual fallback when no API key exists
def test_missing_api_key(
    assignment,
    monkeypatch,
):

    monkeypatch.delenv(
        "GEMINI_API_KEY",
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

    client.models.generate_content.assert_not_called()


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

    client.models.generate_content.assert_called_once()


# Test rejection of invalid AI workload estimates
def test_invalid_ai_estimate(
    estimator,
    assignment,
    client,
):

    client.models.generate_content.return_value.text = (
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

    client.models.generate_content.return_value.text = (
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


def test_gemini_request(assignment, monkeypatch):
    """Exercise SDK serialization and parsing without contacting Google."""

    monkeypatch.delenv("PATHFINDER_AI_MODEL", raising=False)
    assignment["description"] = "<p>Practice</p> https://example.invalid/task"
    estimate = {
        "estimated_minutes": 60,
        "minimum_minutes": 30,
        "maximum_minutes": 90,
        "confidence": "Medium",
        "reasoning": "Practice exercises.",
    }

    def respond(request):
        """Check the outgoing request and return a synthetic candidate."""

        assert request.url.path.endswith("/gemini-3.1-flash-lite:generateContent")
        body = json.loads(request.content)
        data = json.loads(body["contents"][0]["parts"][0]["text"])
        assert data == {
            "title": assignment["title"],
            "category": assignment["category"],
            "description": "Practice [link removed]",
        }
        config = body["generationConfig"]
        assert config["responseMimeType"] == "application/json"
        assert set(config["responseJsonSchema"]["required"]) == set(estimate)
        return httpx2.Response(200, json={
            "candidates": [{
                "content": {
                    "role": "model",
                    "parts": [{"text": json.dumps(estimate)}],
                },
            }],
        })

    with httpx2.Client(transport=httpx2.MockTransport(respond)) as transport:
        with genai.Client(
            api_key="synthetic",
            vertexai=False,
            http_options={"httpx_client": transport},
        ) as client:
            result = WorkloadEstimator(client=client).estimate_assignment(
                assignment, allow_external=True
            )

    assert result == {**estimate, "source": "AI"}


@pytest.mark.parametrize("use_environment", [True, False])
def test_gemini_configuration(monkeypatch, assignment, client, use_environment):
    """Check both configuration paths and defer client creation until consent."""

    factory = Mock(return_value=client)
    monkeypatch.setattr(genai, "Client", factory)
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-environment")
    monkeypatch.setenv("PATHFINDER_AI_MODEL", "test-model")
    estimator = WorkloadEstimator(
        api_key=None if use_environment else " synthetic-session "
    )
    estimator.estimate_assignment(assignment)
    factory.assert_not_called()

    estimator.estimate_assignment(assignment, allow_external=True)
    expected = "synthetic-environment" if use_environment else "synthetic-session"
    assert factory.call_args.kwargs["api_key"] == expected
    assert client.models.generate_content.call_args.kwargs["model"] == "test-model"


@pytest.mark.parametrize("text", [None, "", "invalid JSON"])
def test_unusable_response(estimator, assignment, client, text):
    """Fall back to manual input for blocked or malformed responses."""

    client.models.generate_content.return_value.text = text
    result = estimator.estimate_assignment(assignment, allow_external=True)
    assert result["source"] == "Manual required"


@pytest.mark.parametrize("failure", [
    errors.ClientError(403, {"error": {"message": "private request"}}),
    errors.ServerError(503, {"error": {"message": "private request"}}),
    httpx2.ReadTimeout("private request"),
])
def test_gemini_failure(estimator, assignment, client, failure):
    """Keep provider and transport error details out of the result."""

    client.models.generate_content.side_effect = failure
    result = estimator.estimate_assignment(assignment, allow_external=True)
    assert result["source"] == "Manual required"
    assert "private request" not in str(result)


def test_quota_exhaustion(estimator, assignment, client):
    """Stop external requests for this batch while keeping local hints."""

    service = Mock()
    service.get_pending_assignments.return_value = [
        assignment,
        dict(assignment, id="second"),
        dict(assignment, id="hint", title="Practice [[~30 minutes]]"),
        dict(assignment, id="manual", manual_override=True),
        dict(assignment, id="existing", ai_minutes=45),
    ]
    client.models.generate_content.side_effect = errors.ClientError(429, {})
    results = estimator.estimate_pending(service, allow_external=True)
    assert estimator.rate_limited
    client.models.generate_content.assert_called_once()
    assert [item["estimated_minutes"] for item in results] == [None, None, 30]
    service.update_assignment.assert_called_once()
    assert service.update_assignment.call_args.args == ("hint",)

    client.models.generate_content.side_effect = None
    service.get_pending_assignments.return_value = [assignment]
    results = estimator.estimate_pending(service, allow_external=True)
    assert not estimator.rate_limited
    assert results[0]["estimated_minutes"] == 270


@pytest.fixture
def settings_app(tmp_path, monkeypatch, assignment, client):
    """Run Settings with isolated assignments and a synthetic Gemini client."""

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(genai, "Client", Mock(return_value=client))
    service = AssignmentService(tmp_path)
    settings = dict(DEFAULT_SETTINGS, canvas_enabled=True, estimation_mode="ai")
    monkeypatch.setattr(service.settings_service, "load_settings", lambda: settings)
    monkeypatch.setattr("services.assignment_service.AssignmentService", lambda: service)
    monkeypatch.setattr("services.data_service.DataService", lambda: service.data_service)
    monkeypatch.setattr(
        "services.settings_service.SettingsService", lambda: service.settings_service
    )
    monkeypatch.setattr("services.calendar_service.TOKEN_FILE", tmp_path / "unused")
    monkeypatch.setattr("services.calendar_service.CREDENTIALS_FILE", tmp_path / "unused")
    service.save_assignments([
        dict(assignment, id=str(index), due_datetime="2025-01-01T12:00:00")
        for index in range(2)
    ])
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"),
        default_timeout=20,
    )
    app.session_state["active_page"] = "Settings"
    app.run()
    assert not app.exception
    return app


def test_settings_no_key(settings_app, client):
    """Local-only estimation explains missing hints without claiming success."""

    app = settings_app
    assert any("Without an API key" in item.value for item in app.caption)
    app.button(key="generate_workload_estimates").click().run()
    assert not app.exception
    assert any("Enter a Gemini API key" in item.value for item in app.info)
    assert not any("generated" in item.value for item in app.success)
    assert app.dataframe[0].value["Confidence"].tolist() == ["N/A", "N/A"]
    client.models.generate_content.assert_not_called()


def test_settings_no_consent(settings_app, client):
    """Entering a key hides the setup hint and still requires consent."""

    app = settings_app
    app.text_input(key="settings_gemini_api_key").set_value("synthetic").run()
    assert not any("Without an API key" in item.value for item in app.caption)
    assert not app.checkbox(key="ai_consent_0").value
    app.button(key="generate_workload_estimates").click().run()
    assert not app.exception
    assert any("Allow Gemini" in item.value for item in app.info)
    client.models.generate_content.assert_not_called()


@pytest.mark.parametrize("remaining", [0, 1])
def test_settings_estimation_count(settings_app, client, remaining):
    """Refresh the count and button immediately while keeping results visible."""

    app = settings_app
    if remaining:
        client.models.generate_content.side_effect = [
            client.models.generate_content.return_value,
            Mock(text=None),
        ]

    assert app.metric[0].value == "2"
    app.text_input(key="settings_gemini_api_key").set_value("synthetic").run()
    app.checkbox(key="ai_consent_0").check().run()
    app.button(key="generate_workload_estimates").click().run()
    assert not app.exception
    assert app.metric[0].value == str(remaining)
    assert app.button(key="generate_workload_estimates").disabled == (remaining == 0)
    assert len(app.dataframe[0].value) == 2
    assert any(f"{2 - remaining} workload estimate" in item.value for item in app.success)
    app.run()
    assert client.models.generate_content.call_count == 2


def test_session_input_and_consent(settings_app, client):
    """Keep the synthetic entry across navigation and forget it when cleared."""

    app = settings_app
    field = "settings_gemini_api_key"
    app.text_input(key=field).set_value("synthetic").run()
    app.checkbox(key="ai_consent_0").check().run()
    app.button(key="nav_Focus Mode").click().run()
    app.button(key="nav_Settings").click().run()
    assert not app.exception
    assert app.text_input(key=field).value == "synthetic"
    assert not app.checkbox(key="ai_consent_0").value
    app.checkbox(key="ai_consent_0").check().run()
    app.text_input(key=field).set_value("replacement").run()
    assert not app.checkbox(key="ai_consent_0").value
    app.text_input(key=field).set_value("").run()
    app.button(key="nav_Focus Mode").click().run()
    app.button(key="nav_Settings").click().run()
    assert not app.exception
    assert not app.text_input(key=field).value
    assert "gemini_session_key" not in app.session_state
    client.models.generate_content.assert_not_called()


@pytest.mark.parametrize("failure, guidance", [
    (errors.ClientError(400, {"error": {"message": "private"}}), "API key"),
    (errors.ClientError(403, {"error": {"message": "private"}}), "permissions"),
    (errors.ServerError(503, {"error": {"message": "private"}}), "unavailable"),
    (httpx2.ReadTimeout("private"), "connection"),
])
def test_provider_guidance(settings_app, client, failure, guidance):
    """Explain common failures once without displaying the provider response."""

    app = settings_app
    client.models.generate_content.side_effect = failure
    app.text_input(key="settings_gemini_api_key").set_value("synthetic").run()
    app.checkbox(key="ai_consent_0").check().run()
    app.button(key="generate_workload_estimates").click().run()
    assert not app.exception
    client.models.generate_content.assert_called_once()
    assert guidance in app.warning[0].value
    assert "private" not in app.warning[0].value
    assert app.metric[0].value == "2"
    client.models.generate_content.side_effect = None
    app.button(key="generate_workload_estimates").click().run()
    assert app.metric[0].value == "0"


def test_auth_failure_still_extracts_hints(estimator, assignment, client):
    """A blocked provider leaves local duration extraction available."""

    client.models.generate_content.side_effect = errors.ClientError(401, {})
    service = Mock()
    service.get_pending_assignments.return_value = [
        assignment,
        dict(assignment, id="next"),
        dict(assignment, id="local", title="Practice [[30 min]]"),
    ]
    results = estimator.estimate_pending(service, allow_external=True)
    client.models.generate_content.assert_called_once()
    assert [item["estimated_minutes"] for item in results] == [None, None, 30]
