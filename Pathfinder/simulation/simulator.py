"""
Pathfinder - Student Simulation Engine

Simulates student progress over multiple days using
Bayesian inference, expected utility, mastery improvements,
and probabilistic stress transitions.
"""

from copy import deepcopy
from random import Random

from model.utility import PASS_REWARD, STRESS_PENALTY
from services.study_planner import (
    StudyPlanner,
    calculate_overall_mastery,
    validate_concepts,
)

# Assumed learning rates based on concept difficulty
LEARNING_RATES = {
    "Easy": 20,
    "Hard": 15,
}


# Calculate mastery improvement from a simulated study session
def calculate_mastery_gain(mastery, difficulty, duration_minutes):

    if not 0 <= mastery <= 100:
        raise ValueError("Mastery must be between 0 and 100")

    if difficulty not in LEARNING_RATES:
        raise ValueError("Invalid concept difficulty")

    if duration_minutes < 0:
        raise ValueError("Duration cannot be negative")

    study_hours = duration_minutes / 60
    learning_rate = LEARNING_RATES[difficulty]
    mastery_gap = 1 - mastery / 100

    improvement = learning_rate * study_hours * mastery_gap

    return min(improvement, 100 - mastery)


# Apply mastery improvements to the studied concepts
def apply_study_plan(concepts, study_blocks):

    updated_concepts = deepcopy(concepts)

    for block in study_blocks:

        for concept in updated_concepts:

            if concept["name"] != block["concept"]:
                continue

            improvement = calculate_mastery_gain(
                mastery=concept["mastery"],
                difficulty=concept["difficulty"],
                duration_minutes=block["duration_minutes"],
            )

            concept["mastery"] = min(
                100,
                concept["mastery"] + improvement,
            )

            break

    return updated_concepts


# Sample future stress using the predicted probability
def sample_future_stress(high_stress_probability, rng):

    if not 0 <= high_stress_probability <= 1:
        raise ValueError("Invalid stress probability")

    if rng.random() < high_stress_probability:
        return "High"

    return "Low"


class StudentSimulator:
    """
    Simulates a student's exam preparation period
    by generating and completing a study plan each day.

    Mastery improvements and stress transitions are based
    on assumed learning rates and model probabilities.
    """

    # Initialize the simulation engine
    def __init__(
        self,
        pass_reward=PASS_REWARD,
        stress_penalty=STRESS_PENALTY,
        seed=42,
    ):

        self.planner = StudyPlanner(
            pass_reward=pass_reward,
            stress_penalty=stress_penalty,
        )

        self.seed = seed

    # Simulate the student's preparation until exam day
    def simulate(self, profile):

        student = deepcopy(profile)

        validate_concepts(student["concepts"])

        if (
            not isinstance(student["days_remaining"], int)
            or student["days_remaining"] < 0
        ):
            raise ValueError(
                "Days remaining must be a non-negative integer"
            )

        if student["current_stress"] not in [
            "Low", "Medium", "High"
        ]:
            raise ValueError("Invalid stress level")

        # Initialize a reproducible random number generator
        rng = Random(self.seed)

        history = []

        initial_mastery = calculate_overall_mastery(
            student["concepts"]
        )

        initial_stress = student["current_stress"]

        total_study_minutes = 0
        day = 1

        # Repeat until exam day
        while student["days_remaining"] > 0:

            mastery_before = calculate_overall_mastery(
                student["concepts"]
            )

            concepts_before = deepcopy(student["concepts"])
            stress_before = student["current_stress"]

            # Generate the daily study recommendation
            plan = self.planner.generate_plan(
                course_code=student["course_code"],
                concepts=student["concepts"],
                days_remaining=student["days_remaining"],
                current_stress=student["current_stress"],
            )

            recommendation = plan["analysis"]["recommended_action"]

            # Simulate completion of the study sessions
            student["concepts"] = apply_study_plan(
                student["concepts"],
                plan["study_blocks"],
            )

            # Sample future stress from the Bayesian prediction
            student["current_stress"] = sample_future_stress(
                recommendation["high_stress_probability"],
                rng,
            )

            mastery_after = calculate_overall_mastery(
                student["concepts"]
            )

            total_study_minutes += plan["total_minutes"]

            # Record the daily simulation results
            daily_result = {
                "day": day,
                "days_remaining": student["days_remaining"],
                "action": recommendation["action"],
                "duration_minutes": plan["total_minutes"],
                "mastery_before": mastery_before,
                "mastery_after": mastery_after,
                "mastery_gain": mastery_after - mastery_before,
                "concepts_before": concepts_before,
                "concepts_after": deepcopy(student["concepts"]),
                "stress_before": stress_before,
                "stress_after": student["current_stress"],
                "pass_probability": recommendation[
                    "pass_probability"
                ],
                "high_stress_probability": recommendation[
                    "high_stress_probability"
                ],
                "expected_utility": recommendation[
                    "expected_utility"
                ],
                "readiness": plan["analysis"]["readiness"],
                "actions": plan["analysis"]["actions"],
                "study_blocks": plan["study_blocks"],
            }

            history.append(daily_result)

            # Advance to the next day
            student["days_remaining"] -= 1
            day += 1

        final_mastery = calculate_overall_mastery(
            student["concepts"]
        )

        # Count the number of times each action was selected
        action_counts = {
            "Intensive": 0,
            "Review": 0,
            "Rest": 0,
        }

        for result in history:
            action_counts[result["action"]] += 1

        # Return the complete simulation summary
        return {
            "profile_name": profile["name"],
            "course_code": profile["course_code"],
            "days_simulated": len(history),
            "seed": self.seed,
            "initial_mastery": initial_mastery,
            "final_mastery": final_mastery,
            "total_mastery_gain": final_mastery - initial_mastery,
            "initial_stress": initial_stress,
            "final_stress": student["current_stress"],
            "total_study_minutes": total_study_minutes,
            "action_counts": action_counts,
            "final_concepts": deepcopy(student["concepts"]),
            "history": history,
        }
