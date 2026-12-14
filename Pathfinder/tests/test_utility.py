# Pathfinder - Expected Utility Tests

import pytest

from model.utility import (
    ACTION_DURATION,
    PASS_REWARD,
    STRESS_PENALTY,
    StudyDecisionEngine,
    calculate_expected_utility,
)


# Create a decision engine
@pytest.fixture
def engine():

    return StudyDecisionEngine()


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


# Test default utility weights
def test_default_weights():

    assert PASS_REWARD == 100

    assert STRESS_PENALTY == 35


# Test study action durations
def test_action_durations():

    assert ACTION_DURATION["Intensive"] == 5

    assert ACTION_DURATION["Review"] == 1

    assert ACTION_DURATION["Rest"] == 0


# Test a standard expected utility calculation
def test_expected_utility_calculation():

    result = calculate_expected_utility(
        0.80,
        0.40,
    )

    assert result == pytest.approx(66.0)


# Test the best possible outcome
def test_maximum_utility():

    result = calculate_expected_utility(
        1.0,
        0.0,
    )

    assert result == pytest.approx(100.0)


# Test the worst possible outcome
def test_minimum_utility():

    result = calculate_expected_utility(
        0.0,
        1.0,
    )

    assert result == pytest.approx(-35.0)


# Test a neutral outcome
def test_zero_utility():

    result = calculate_expected_utility(
        0.0,
        0.0,
    )

    assert result == pytest.approx(0.0)


# Test custom utility weights
def test_custom_weights():

    result = calculate_expected_utility(
        0.80,
        0.40,
        pass_reward=150,
        stress_penalty=50,
    )

    assert result == pytest.approx(100.0)


# Test invalid probability values
@pytest.mark.parametrize(
    "pass_probability, stress_probability",
    [
        (-0.1, 0.5),
        (1.1, 0.5),
        (0.5, -0.1),
        (0.5, 1.1),
    ],
)
def test_invalid_probabilities(
    pass_probability,
    stress_probability,
):

    with pytest.raises(ValueError):

        calculate_expected_utility(
            pass_probability,
            stress_probability,
        )


# Test invalid utility weights
@pytest.mark.parametrize(
    "reward, penalty",
    [
        (-100, 35),
        (100, -35),
    ],
)
def test_invalid_weights(reward, penalty):

    with pytest.raises(ValueError):

        calculate_expected_utility(
            0.80,
            0.40,
            pass_reward=reward,
            stress_penalty=penalty,
        )


# Test that every available action is evaluated
def test_evaluate_actions(engine, evidence):

    actions = engine.evaluate_actions(evidence)

    assert len(actions) == 3

    assert {
        action["action"]
        for action in actions
    } == {
        "Intensive",
        "Review",
        "Rest",
    }


# Test expected utility for intensive study
def test_intensive_utility(engine, evidence):

    actions = engine.evaluate_actions(evidence)

    intensive = next(
        action for action in actions
        if action["action"] == "Intensive"
    )

    assert intensive["expected_utility"] == pytest.approx(
        52.75
    )


# Test expected utility for review
def test_review_utility(engine, evidence):

    actions = engine.evaluate_actions(evidence)

    review = next(
        action for action in actions
        if action["action"] == "Review"
    )

    assert review["expected_utility"] == pytest.approx(
        54.60
    )


# Test expected utility for rest
def test_rest_utility(engine, evidence):

    actions = engine.evaluate_actions(evidence)

    rest = next(
        action for action in actions
        if action["action"] == "Rest"
    )

    assert rest["expected_utility"] == pytest.approx(
        44.30
    )


# Test that actions are ranked by expected utility
def test_action_ranking(engine, evidence):

    actions = engine.evaluate_actions(evidence)

    utilities = [
        action["expected_utility"]
        for action in actions
    ]

    assert utilities == sorted(
        utilities,
        reverse=True,
    )


# Test the optimal recommendation
def test_recommended_action(engine, evidence):

    recommendation = engine.recommend_action(evidence)

    assert recommendation["action"] == "Review"


# Test that intensive study is preferred without a stress penalty
def test_no_stress_penalty(evidence):

    engine = StudyDecisionEngine(
        pass_reward=100,
        stress_penalty=0,
    )

    recommendation = engine.recommend_action(evidence)

    assert recommendation["action"] == "Intensive"


# Test that a large stress penalty encourages rest
def test_high_stress_penalty(evidence):

    engine = StudyDecisionEngine(
        pass_reward=100,
        stress_penalty=200,
    )

    recommendation = engine.recommend_action(evidence)

    assert recommendation["action"] == "Rest"


# Test that the recommendation maximizes expected utility
def test_recommendation_is_optimal(engine, evidence):

    actions = engine.evaluate_actions(evidence)

    recommendation = engine.recommend_action(evidence)

    assert recommendation["expected_utility"] == max(
        action["expected_utility"]
        for action in actions
    )


# Test that a complete student analysis is returned
def test_complete_analysis(engine, evidence):

    analysis = engine.analyze_student(evidence)

    assert analysis["evidence"] == evidence

    assert len(analysis["readiness"]) == 3

    assert len(analysis["actions"]) == 3

    assert analysis["recommended_action"]["action"] == "Review"

    assert analysis["pass_reward"] == 100

    assert analysis["stress_penalty"] == 35


# Test that analysis does not modify the original evidence
def test_evidence_not_modified(engine, evidence):

    original = evidence.copy()

    engine.analyze_student(evidence)

    assert evidence == original
