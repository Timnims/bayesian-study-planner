"""
Pathfinder - Intelligent Study Planner

Converts student information into Bayesian evidence,
prioritizes concepts, and generates personalized study plans.
"""

from math import floor

from model.utility import (
    PASS_REWARD,
    STRESS_PENALTY,
    StudyDecisionEngine,
)

# Concept difficulty weights
DIFFICULTY_WEIGHTS = {
    "Easy": 1.0,
    "Hard": 1.5,
}

# Minimum study block duration in minutes
BLOCK_MINUTES = 15


# Convert numerical mastery into a Bayesian state
def classify_mastery(mastery):

    if not 0 <= mastery <= 100:
        raise ValueError("Mastery must be between 0 and 100")

    if mastery < 40:
        return "Low"

    if mastery < 75:
        return "Medium"

    return "High"


# Convert days remaining into a Bayesian state
def classify_days(days):

    if days < 0:
        raise ValueError("Days remaining cannot be negative")

    if days <= 2:
        return "Urgent"

    if days <= 7:
        return "Soon"

    return "Far"


# Validate the student's concept information
def validate_concepts(concepts):

    if len(concepts) != 3:
        raise ValueError("Exactly three concepts are required")

    for concept in concepts:

        for field in ["name", "difficulty", "mastery"]:

            if field not in concept:
                raise ValueError(f"Missing concept field: {field}")

        if (
            not isinstance(concept["name"], str)
            or not concept["name"].strip()
        ):
            raise ValueError("Concept name cannot be empty")

        if concept["difficulty"] not in DIFFICULTY_WEIGHTS:
            raise ValueError("Invalid concept difficulty")

        if not 0 <= concept["mastery"] <= 100:
            raise ValueError("Mastery must be between 0 and 100")

    names = [concept["name"] for concept in concepts]

    if len(set(names)) != len(names):
        raise ValueError("Concept names must be unique")


# Calculate average mastery across all concepts
def calculate_overall_mastery(concepts):

    return sum(
        concept["mastery"] for concept in concepts
    ) / len(concepts)


# Calculate study priority based on mastery and difficulty
def calculate_priority(concept):

    mastery_gap = 100 - concept["mastery"]

    difficulty_weight = DIFFICULTY_WEIGHTS[
        concept["difficulty"]
    ]

    return mastery_gap * difficulty_weight


# Convert student information into Bayesian evidence
def build_evidence(concepts, days_remaining, current_stress):

    validate_concepts(concepts)

    if current_stress not in ["Low", "Medium", "High"]:
        raise ValueError("Invalid stress level")

    overall_mastery = calculate_overall_mastery(concepts)

    return {
        "Concept1Difficulty": concepts[0]["difficulty"],
        "Concept2Difficulty": concepts[1]["difficulty"],
        "Concept3Difficulty": concepts[2]["difficulty"],
        "Mastery": classify_mastery(overall_mastery),
        "DaysRemaining": classify_days(days_remaining),
        "CurrentStress": current_stress,
    }


def allocate_study_time(concepts, total_minutes):
    """
    Allocate study time proportionally to concept priorities.

    Uses 15-minute blocks and distributes remaining blocks
    according to the largest fractional remainders.
    """

    validate_concepts(concepts)

    if total_minutes < 0 or total_minutes % BLOCK_MINUTES != 0:
        raise ValueError(
            "Study time must be a non-negative multiple of 15"
        )

    if total_minutes == 0:
        return []

    priorities = [
        calculate_priority(concept)
        for concept in concepts
    ]

    total_priority = sum(priorities)

    # Distribute time equally if all concepts are fully mastered
    if total_priority == 0:
        weights = [1] * len(concepts)
    else:
        weights = priorities

    total_weight = sum(weights)
    total_blocks = total_minutes // BLOCK_MINUTES

    # Calculate the ideal number of blocks for each concept
    ideal_blocks = [
        total_blocks * weight / total_weight
        for weight in weights
    ]

    allocated_blocks = [
        floor(blocks) for blocks in ideal_blocks
    ]

    remaining_blocks = total_blocks - sum(allocated_blocks)

    # Rank concepts by fractional remainder and priority
    ranked_indices = sorted(
        range(len(concepts)),
        key=lambda index: (
            ideal_blocks[index] - allocated_blocks[index],
            priorities[index],
        ),
        reverse=True,
    )

    # Distribute the remaining study blocks
    for index in ranked_indices[:remaining_blocks]:
        allocated_blocks[index] += 1

    study_blocks = []

    for index, concept in enumerate(concepts):

        minutes = allocated_blocks[index] * BLOCK_MINUTES

        if minutes == 0:
            continue

        study_blocks.append({
            "concept": concept["name"],
            "difficulty": concept["difficulty"],
            "mastery": concept["mastery"],
            "priority": priorities[index],
            "duration_minutes": minutes,
        })

    # Schedule the highest priority concepts first
    study_blocks.sort(
        key=lambda block: block["priority"],
        reverse=True,
    )

    return study_blocks


class StudyPlanner:
    """
    Combines student information, Bayesian decision-making,
    and concept prioritization to generate study plans.
    """

    # Initialize the study planner
    def __init__(
        self,
        pass_reward=PASS_REWARD,
        stress_penalty=STRESS_PENALTY,
    ):

        self.decision_engine = StudyDecisionEngine(
            pass_reward=pass_reward,
            stress_penalty=stress_penalty,
        )

    # Generate a personalized study plan
    def generate_plan(
        self,
        course_code,
        concepts,
        days_remaining,
        current_stress,
    ):

        evidence = build_evidence(
            concepts,
            days_remaining,
            current_stress,
        )

        analysis = self.decision_engine.analyze_student(
            evidence
        )

        recommendation = analysis["recommended_action"]

        total_minutes = recommendation["duration"] * 60

        study_blocks = allocate_study_time(
            concepts,
            total_minutes,
        )

        return {
            "course_code": course_code,
            "days_remaining": days_remaining,
            "current_stress": current_stress,
            "overall_mastery": calculate_overall_mastery(
                concepts
            ),
            "concepts": concepts,
            "analysis": analysis,
            "study_blocks": study_blocks,
            "total_minutes": total_minutes,
        }
