# Pathfinder - Student Simulation Tests

from copy import deepcopy

import pytest

from simulation.profiles import (
    get_all_profiles,
    get_profile,
)
from simulation.simulator import (
    StudentSimulator,
    calculate_mastery_gain,  # noqa: F401
)


# Create a simulator with reproducible randomness
@pytest.fixture
def simulator():

    return StudentSimulator(seed=42)


# Test that all three demonstration profiles exist
def test_profile_count():

    assert len(get_all_profiles()) == 3


# Test that profiles contain three concepts
@pytest.mark.parametrize(
    "name",
    [
        "struggling",
        "average",
        "advanced",
    ],
)
def test_profile_concepts(name):

    profile = get_profile(name)

    assert len(profile["concepts"]) == 3

    assert all(
        0 <= concept["mastery"] <= 100
        for concept in profile["concepts"]
    )


# Test that retrieving a profile returns an independent copy
def test_profile_independence():

    profile = get_profile("average")

    profile["concepts"][0]["mastery"] = 0

    original = get_profile("average")

    assert original["concepts"][0]["mastery"] == 80


# Test that the simulation covers the correct number of days
@pytest.mark.parametrize(
    "name, expected_days",
    [
        ("struggling", 2),
        ("average", 4),
        ("advanced", 3),
    ],
)
def test_simulation_duration(
    simulator,
    name,
    expected_days,
):

    result = simulator.simulate(
        get_profile(name)
    )

    assert result["days_simulated"] == expected_days

    assert len(result["history"]) == expected_days


# Test that the struggling student initially studies intensively
def test_struggling_student_action(simulator):

    result = simulator.simulate(
        get_profile("struggling")
    )

    assert result["history"][0]["action"] == "Intensive"


# Test that the average student initially reviews
def test_average_student_action(simulator):

    result = simulator.simulate(
        get_profile("average")
    )

    assert result["history"][0]["action"] == "Review"


# Test that the advanced student initially rests
def test_advanced_student_action(simulator):

    result = simulator.simulate(
        get_profile("advanced")
    )

    assert result["history"][0]["action"] == "Rest"


# Test that studying improves overall mastery
def test_mastery_improvement(simulator):

    result = simulator.simulate(
        get_profile("struggling")
    )

    assert (
        result["final_mastery"]
        > result["initial_mastery"]
    )


# Test that mastery remains within valid bounds
def test_mastery_bounds(simulator):

    for name in [
        "struggling",
        "average",
        "advanced",
    ]:

        result = simulator.simulate(
            get_profile(name)
        )

        for day in result["history"]:

            assert 0 <= day["mastery_before"] <= 100

            assert 0 <= day["mastery_after"] <= 100


# Test that resting does not increase mastery
def test_rest_mastery(simulator):

    result = simulator.simulate(
        get_profile("advanced")
    )

    first_day = result["history"][0]

    assert first_day["action"] == "Rest"

    assert first_day["mastery_after"] == pytest.approx(
        first_day["mastery_before"]
    )


# Test that resting requires no study time
def test_rest_duration(simulator):

    result = simulator.simulate(
        get_profile("advanced")
    )

    assert result["history"][0]["duration_minutes"] == 0


# Test that total study time matches daily study sessions
def test_total_study_time(simulator):

    result = simulator.simulate(
        get_profile("average")
    )

    calculated_total = sum(
        day["duration_minutes"]
        for day in result["history"]
    )

    assert (
        result["total_study_minutes"]
        == calculated_total
    )


# Test that total mastery gain is calculated correctly
def test_total_mastery_gain(simulator):

    result = simulator.simulate(
        get_profile("average")
    )

    assert result["total_mastery_gain"] == pytest.approx(
        result["final_mastery"]
        - result["initial_mastery"]
    )


# Test that simulated exam success probabilities are valid
def test_exam_probability_bounds(simulator):

    result = simulator.simulate(
        get_profile("average")
    )

    for day in result["history"]:

        assert 0 <= day["pass_probability"] <= 1


# Test that simulated stress probabilities are valid
def test_stress_probability_bounds(simulator):

    result = simulator.simulate(
        get_profile("average")
    )

    for day in result["history"]:

        assert 0 <= day["high_stress_probability"] <= 1


# Test that action counts match the simulation duration
def test_action_counts(simulator):

    result = simulator.simulate(
        get_profile("average")
    )

    assert sum(
        result["action_counts"].values()
    ) == result["days_simulated"]


# Test that mastery carries over between consecutive days
def test_daily_mastery_continuity(simulator):

    result = simulator.simulate(
        get_profile("average")
    )

    history = result["history"]

    for index in range(1, len(history)):

        assert history[index]["mastery_before"] == pytest.approx(
            history[index - 1]["mastery_after"]
        )


# Test that stress carries over between consecutive days
def test_daily_stress_continuity(simulator):

    result = simulator.simulate(
        get_profile("average")
    )

    history = result["history"]

    for index in range(1, len(history)):

        assert (
            history[index]["stress_before"]
            == history[index - 1]["stress_after"]
        )


# Test that identical seeds produce reproducible simulations
def test_reproducible_simulation():

    first = StudentSimulator(seed=42)

    second = StudentSimulator(seed=42)

    profile = get_profile("average")

    assert first.simulate(profile) == second.simulate(profile)


# Test that simulation does not modify the original profile
def test_profile_not_modified(simulator):

    profile = get_profile("average")

    original = deepcopy(profile)

    simulator.simulate(profile)

    assert profile == original
