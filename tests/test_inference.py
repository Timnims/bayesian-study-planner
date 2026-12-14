# Pathfinder - Bayesian Inference Tests

from collections import Counter
from itertools import product

import pytest

from model.bayesian_network import (
    EXAM_STRESS_MODIFIER,
    EXAM_SUCCESS_TABLE,
    EXAM_TIME_MODIFIER,
    FUTURE_STRESS_TABLE,
    READINESS_TABLE,
    STATES,
    STRESS_TIME_MODIFIER,
)
from model.inference import EVIDENCE_VARIABLES, StudyInference
from model.utility import StudyDecisionEngine


# Create a fresh inference engine
@pytest.fixture
def inference():

    return StudyInference()


# Create a fictional student profile
@pytest.fixture
def evidence():

    return {
        "Concept1Difficulty": "Easy",
        "Concept2Difficulty": "Hard",
        "Concept3Difficulty": "Hard",
        "Mastery": "Medium",
        "DaysRemaining": "Soon",
        "CurrentStress": "Medium",
    }


# Test that valid evidence is accepted
def test_valid_evidence(inference, evidence):

    inference.validate_evidence(evidence)


# Test that missing evidence is rejected
def test_missing_evidence(inference, evidence):

    del evidence["Mastery"]

    with pytest.raises(ValueError):

        inference.validate_evidence(evidence)


# Test that invalid states are rejected
def test_invalid_evidence(inference, evidence):

    evidence["Mastery"] = "Unknown"

    with pytest.raises(ValueError):

        inference.validate_evidence(evidence)


# Test the expected readiness distribution
def test_readiness_distribution(inference, evidence):

    readiness = inference.get_readiness(evidence)

    assert readiness["Poor"] == pytest.approx(0.20)

    assert readiness["Moderate"] == pytest.approx(0.65)

    assert readiness["Good"] == pytest.approx(0.15)


# Test readiness probability normalization
def test_readiness_normalization(inference, evidence):

    readiness = inference.get_readiness(evidence)

    assert sum(readiness.values()) == pytest.approx(1.0)


# Test that higher mastery improves readiness
def test_mastery_improves_readiness(inference, evidence):

    evidence["Mastery"] = "Low"

    low = inference.get_readiness(evidence)

    evidence["Mastery"] = "High"

    high = inference.get_readiness(evidence)

    assert high["Good"] > low["Good"]

    assert high["Poor"] < low["Poor"]


# Test that difficult concepts reduce readiness
def test_difficulty_affects_readiness(inference, evidence):

    evidence["Concept1Difficulty"] = "Easy"
    evidence["Concept2Difficulty"] = "Easy"
    evidence["Concept3Difficulty"] = "Easy"

    easy = inference.get_readiness(evidence)

    evidence["Concept1Difficulty"] = "Hard"
    evidence["Concept2Difficulty"] = "Hard"
    evidence["Concept3Difficulty"] = "Hard"

    hard = inference.get_readiness(evidence)

    assert easy["Good"] > hard["Good"]

    assert hard["Poor"] > easy["Poor"]


# Test intensive study predictions
def test_intensive_prediction(inference, evidence):

    result = inference.predict_action(
        evidence,
        "Intensive",
    )

    assert result["pass_probability"] == pytest.approx(0.79)

    assert result["high_stress_probability"] == pytest.approx(0.75)


# Test review study predictions
def test_review_prediction(inference, evidence):

    result = inference.predict_action(
        evidence,
        "Review",
    )

    assert result["pass_probability"] == pytest.approx(0.6685)

    assert result["high_stress_probability"] == pytest.approx(0.35)


# Test rest predictions
def test_rest_prediction(inference, evidence):

    result = inference.predict_action(
        evidence,
        "Rest",
    )

    assert result["pass_probability"] == pytest.approx(0.485)

    assert result["high_stress_probability"] == pytest.approx(0.12)


# Test probability normalization for every action
@pytest.mark.parametrize(
    "action",
    ["Intensive", "Review", "Rest"],
)
def test_prediction_normalization(
    inference,
    evidence,
    action,
):

    result = inference.predict_action(
        evidence,
        action,
    )

    assert (
        result["pass_probability"]
        + result["fail_probability"]
    ) == pytest.approx(1.0)

    assert (
        result["high_stress_probability"]
        + result["low_stress_probability"]
    ) == pytest.approx(1.0)


# Test that all study actions are evaluated
def test_evaluate_all_actions(inference, evidence):

    results = inference.evaluate_all_actions(evidence)

    assert len(results) == 3

    assert {
        result["action"]
        for result in results
    } == {
        "Intensive",
        "Review",
        "Rest",
    }


# Test that intensive study improves exam success
def test_intensive_improves_exam_success(
    inference,
    evidence,
):

    intensive = inference.predict_action(
        evidence,
        "Intensive",
    )

    rest = inference.predict_action(
        evidence,
        "Rest",
    )

    assert (
        intensive["pass_probability"]
        > rest["pass_probability"]
    )


# Test that intensive study increases future stress
def test_intensive_increases_stress(
    inference,
    evidence,
):

    intensive = inference.predict_action(
        evidence,
        "Intensive",
    )

    rest = inference.predict_action(
        evidence,
        "Rest",
    )

    assert (
        intensive["high_stress_probability"]
        > rest["high_stress_probability"]
    )


# Test that exam urgency affects success
def test_exam_urgency(inference, evidence):

    evidence["DaysRemaining"] = "Urgent"

    urgent = inference.predict_action(
        evidence,
        "Review",
    )

    evidence["DaysRemaining"] = "Far"

    far = inference.predict_action(
        evidence,
        "Review",
    )

    assert (
        far["pass_probability"]
        > urgent["pass_probability"]
    )


# Test that current stress affects exam success
def test_current_stress(inference, evidence):

    evidence["CurrentStress"] = "Low"

    low = inference.predict_action(
        evidence,
        "Review",
    )

    evidence["CurrentStress"] = "High"

    high = inference.predict_action(
        evidence,
        "Review",
    )

    assert (
        low["pass_probability"]
        > high["pass_probability"]
    )


def test_full_evidence_grid():
    """Compare variable elimination with direct summation for every input state."""

    engine = StudyDecisionEngine()
    decisions = Counter()
    for values in product(*(STATES[name] for name in EVIDENCE_VARIABLES)):
        evidence = dict(zip(EVIDENCE_VARIABLES, values))
        hard = values[:3].count("Hard")
        mastery, days, stress = values[3:]
        readiness = READINESS_TABLE[mastery][hard]
        result = engine.analyze_student(evidence)
        assert result["readiness"] == pytest.approx(
            dict(zip(STATES["Readiness"], readiness))
        )

        utilities = {}
        for action in STATES["StudyAction"]:
            expected_pass = sum(
                weight * EXAM_SUCCESS_TABLE[state][action]
                for state, weight in zip(STATES["Readiness"], readiness)
            ) + EXAM_TIME_MODIFIER[days] + EXAM_STRESS_MODIFIER[stress]
            expected_stress = (
                FUTURE_STRESS_TABLE[stress][action] + STRESS_TIME_MODIFIER[days]
            )
            utilities[action] = 100 * expected_pass - 35 * expected_stress
            row = next(item for item in result["actions"] if item["action"] == action)
            assert row["pass_probability"] == pytest.approx(expected_pass)
            assert row["high_stress_probability"] == pytest.approx(expected_stress)
            assert row["expected_utility"] == pytest.approx(utilities[action])

        winner = result["recommended_action"]["action"]
        assert utilities[winner] == pytest.approx(max(utilities.values()))
        decisions[winner] += 1

    assert decisions == {"Intensive": 99, "Review": 78, "Rest": 39}
