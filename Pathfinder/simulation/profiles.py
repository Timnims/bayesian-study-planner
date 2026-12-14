"""
Pathfinder - Student Simulation Profiles

Defines fictional student profiles used to evaluate
and demonstrate Pathfinder's adaptive decision-making.
"""

from copy import deepcopy

# Default course information
COURSE_CODE = "COSC 111"
COURSE_NAME = "Introduction to Programming"
EXAM_NAME = "Final Exam"


# Default course concepts
CONCEPTS = [
    {
        "name": "Variables and Data Types",
        "difficulty": "Easy",
    },
    {
        "name": "Conditionals and Loops",
        "difficulty": "Hard",
    },
    {
        "name": "Functions and Methods",
        "difficulty": "Hard",
    },
]


# Create a fictional student profile
def create_profile(
    name,
    description,
    mastery,
    current_stress,
    days_remaining,
):

    concepts = []

    for concept, mastery_value in zip(CONCEPTS, mastery):

        concepts.append({
            "name": concept["name"],
            "difficulty": concept["difficulty"],
            "mastery": mastery_value,
        })

    return {
        "name": name,
        "description": description,
        "course_code": COURSE_CODE,
        "course_name": COURSE_NAME,
        "exam_name": EXAM_NAME,
        "concepts": concepts,
        "current_stress": current_stress,
        "days_remaining": days_remaining,
    }


# Predefined fictional student profiles
PROFILES = {
    "struggling": create_profile(
        name="Struggling Student",
        description=(
            "A student with low mastery and an approaching "
            "exam who needs significant preparation."
        ),
        mastery=[45, 25, 15],
        current_stress="Low",
        days_remaining=2,
    ),
    "average": create_profile(
        name="Average Student",
        description=(
            "A moderately prepared student who needs to "
            "balance further studying with stress management."
        ),
        mastery=[80, 60, 50],
        current_stress="Medium",
        days_remaining=4,
    ),
    "advanced": create_profile(
        name="Advanced Student",
        description=(
            "A well-prepared student experiencing high stress "
            "despite having strong knowledge of the material."
        ),
        mastery=[95, 90, 85],
        current_stress="High",
        days_remaining=3,
    ),
}


# Retrieve an independent copy of a student profile
def get_profile(profile_id):

    if profile_id not in PROFILES:
        raise ValueError(
            f"Unknown student profile: {profile_id}"
        )

    return deepcopy(PROFILES[profile_id])


# Return independent copies of all available student profiles
def get_all_profiles():

    return deepcopy(PROFILES)


# Return the available profile identifiers
def list_profiles():

    return list(PROFILES.keys())
