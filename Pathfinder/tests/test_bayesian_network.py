# Pathfinder - Bayesian Network Tests

import numpy as np
import pytest

from model.bayesian_network import build_model


# Create a fresh Bayesian network for each test
@pytest.fixture
def model():
    return build_model()


# Test that the Bayesian network is valid
def test_model_is_valid(model):

    assert model.check_model() is True


# Test the number of variables
def test_node_count(model):

    assert len(model.nodes()) == 10


# Test the number of dependencies
def test_edge_count(model):

    assert len(model.edges()) == 11


# Test that every variable has a CPD
def test_cpd_count(model):

    assert len(model.get_cpds()) == 10


# Test that all expected variables exist
def test_expected_nodes(model):

    expected_nodes = {
        "Concept1Difficulty",
        "Concept2Difficulty",
        "Concept3Difficulty",
        "Mastery",
        "DaysRemaining",
        "CurrentStress",
        "Readiness",
        "StudyAction",
        "ExamSuccess",
        "FutureStress",
    }

    assert set(model.nodes()) == expected_nodes


# Test the dependencies of student readiness
def test_readiness_dependencies(model):

    expected_parents = {
        "Concept1Difficulty",
        "Concept2Difficulty",
        "Concept3Difficulty",
        "Mastery",
    }

    assert set(
        model.get_parents("Readiness")
    ) == expected_parents


# Test the dependencies of exam success
def test_exam_success_dependencies(model):

    expected_parents = {
        "Readiness",
        "DaysRemaining",
        "CurrentStress",
        "StudyAction",
    }

    assert set(
        model.get_parents("ExamSuccess")
    ) == expected_parents


# Test the dependencies of future stress
def test_future_stress_dependencies(model):

    expected_parents = {
        "CurrentStress",
        "DaysRemaining",
        "StudyAction",
    }

    assert set(
        model.get_parents("FutureStress")
    ) == expected_parents


# Test that all probability distributions sum to one
def test_probability_normalization(model):

    for cpd in model.get_cpds():

        probabilities = cpd.get_values()

        assert np.allclose(
            probabilities.sum(axis=0),
            1.0,
        )


# Test that all probabilities are within valid bounds
def test_probability_bounds(model):

    for cpd in model.get_cpds():

        probabilities = cpd.get_values()

        assert np.all(probabilities >= 0)

        assert np.all(probabilities <= 1)


# Test available study actions
def test_study_action_states(model):

    cpd = model.get_cpds("StudyAction")

    assert set(
        cpd.state_names["StudyAction"]
    ) == {
        "Intensive",
        "Review",
        "Rest",
    }


# Test exam success outcomes
def test_exam_success_states(model):

    cpd = model.get_cpds("ExamSuccess")

    assert set(
        cpd.state_names["ExamSuccess"]
    ) == {
        "Pass",
        "Fail",
    }


# Test student readiness outcomes
def test_readiness_states(model):

    cpd = model.get_cpds("Readiness")

    assert set(
        cpd.state_names["Readiness"]
    ) == {
        "Poor",
        "Moderate",
        "Good",
    }
