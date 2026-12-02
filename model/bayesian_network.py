"""
Pathfinder - Bayesian Study Planner

Defines the Bayesian network structure, variable states,
and handcrafted conditional probability distributions.
"""

from itertools import product

from pgmpy.factors.discrete import TabularCPD
from pgmpy.models import DiscreteBayesianNetwork

# Possible states for each variable
STATES = {
    "Concept1Difficulty": ["Easy", "Hard"],
    "Concept2Difficulty": ["Easy", "Hard"],
    "Concept3Difficulty": ["Easy", "Hard"],
    "Mastery": ["Low", "Medium", "High"],
    "DaysRemaining": ["Urgent", "Soon", "Far"],
    "CurrentStress": ["Low", "Medium", "High"],
    "Readiness": ["Poor", "Moderate", "Good"],
    "StudyAction": ["Intensive", "Review", "Rest"],
    "ExamSuccess": ["Pass", "Fail"],
    "FutureStress": ["Low", "High"],
}


# Bayesian network dependencies
EDGES = [
    ("Concept1Difficulty", "Readiness"),
    ("Concept2Difficulty", "Readiness"),
    ("Concept3Difficulty", "Readiness"),
    ("Mastery", "Readiness"),
    ("Readiness", "ExamSuccess"),
    ("DaysRemaining", "ExamSuccess"),
    ("CurrentStress", "ExamSuccess"),
    ("StudyAction", "ExamSuccess"),
    ("CurrentStress", "FutureStress"),
    ("DaysRemaining", "FutureStress"),
    ("StudyAction", "FutureStress"),
]


# Probabilities of poor, moderate, and good readiness
# Each list is indexed by the number of hard concepts
READINESS_TABLE = {
    "Low": [
        (0.50, 0.40, 0.10),
        (0.65, 0.30, 0.05),
        (0.80, 0.18, 0.02),
        (0.90, 0.09, 0.01),
    ],
    "Medium": [
        (0.10, 0.45, 0.45),
        (0.15, 0.55, 0.30),
        (0.20, 0.65, 0.15),
        (0.35, 0.55, 0.10),
    ],
    "High": [
        (0.01, 0.09, 0.90),
        (0.02, 0.18, 0.80),
        (0.04, 0.26, 0.70),
        (0.08, 0.37, 0.55),
    ],
}


# Baseline probability of passing the exam
EXAM_SUCCESS_TABLE = {
    "Poor": {
        "Intensive": 0.70,
        "Review": 0.40,
        "Rest": 0.22,
    },
    "Moderate": {
        "Intensive": 0.84,
        "Review": 0.75,
        "Rest": 0.53,
    },
    "Good": {
        "Intensive": 0.96,
        "Review": 0.94,
        "Rest": 0.91,
    },
}


# Baseline probability of high future stress
FUTURE_STRESS_TABLE = {
    "Low": {
        "Intensive": 0.45,
        "Review": 0.15,
        "Rest": 0.05,
    },
    "Medium": {
        "Intensive": 0.75,
        "Review": 0.35,
        "Rest": 0.12,
    },
    "High": {
        "Intensive": 0.95,
        "Review": 0.65,
        "Rest": 0.25,
    },
}


# Adjustments to exam success based on time remaining
EXAM_TIME_MODIFIER = {
    "Urgent": -0.08,
    "Soon": 0.00,
    "Far": 0.03,
}


# Adjustments to exam success based on current stress
EXAM_STRESS_MODIFIER = {
    "Low": 0.00,
    "Medium": -0.04,
    "High": -0.10,
}


# Adjustments to future stress based on time remaining
STRESS_TIME_MODIFIER = {
    "Urgent": 0.04,
    "Soon": 0.00,
    "Far": -0.03,
}


# Create a CPD for a variable without parents
def create_prior(variable, probabilities):

    return TabularCPD(
        variable=variable,
        variable_card=len(STATES[variable]),
        values=[[p] for p in probabilities],
        state_names={variable: STATES[variable]},
    )


def create_conditional_cpd(variable, parents, probability_function):
    """
    Generate a CPD by evaluating every possible combination
    of parent states.
    """

    combinations = product(
        *(STATES[parent] for parent in parents)
    )

    columns = []

    for combination in combinations:
        probabilities = probability_function(*combination)
        columns.append(probabilities)

    # pgmpy expects outcomes as rows and parent combinations as columns
    values = [list(row) for row in zip(*columns)]

    return TabularCPD(
        variable=variable,
        variable_card=len(STATES[variable]),
        values=values,
        evidence=parents,
        evidence_card=[
            len(STATES[parent]) for parent in parents
        ],
        state_names={
            name: STATES[name]
            for name in [variable] + parents
        },
    )


# Calculate readiness probabilities from mastery and difficulty
def readiness_probabilities(concept1, concept2, concept3, mastery):

    hard_concepts = [concept1, concept2, concept3].count("Hard")

    return READINESS_TABLE[mastery][hard_concepts]


# Calculate the probabilities of passing and failing
def exam_success_probabilities(readiness, days, stress, action):

    pass_probability = EXAM_SUCCESS_TABLE[readiness][action]

    pass_probability += EXAM_TIME_MODIFIER[days]
    pass_probability += EXAM_STRESS_MODIFIER[stress]

    return (
        pass_probability,
        1 - pass_probability,
    )


# Calculate the probabilities of low and high future stress
def future_stress_probabilities(stress, days, action):

    high_probability = FUTURE_STRESS_TABLE[stress][action]

    high_probability += STRESS_TIME_MODIFIER[days]

    return (
        1 - high_probability,
        high_probability,
    )


# Construct and validate the complete Bayesian network
def build_model():

    model = DiscreteBayesianNetwork(EDGES)

    # Prior distributions for evidence variables
    cpd_concept1 = create_prior(
        "Concept1Difficulty", [0.5, 0.5]
    )

    cpd_concept2 = create_prior(
        "Concept2Difficulty", [0.5, 0.5]
    )

    cpd_concept3 = create_prior(
        "Concept3Difficulty", [0.5, 0.5]
    )

    cpd_mastery = create_prior(
        "Mastery", [0.3, 0.4, 0.3]
    )

    cpd_days = create_prior(
        "DaysRemaining", [0.3, 0.4, 0.3]
    )

    cpd_stress = create_prior(
        "CurrentStress", [0.3, 0.4, 0.3]
    )

    # Uniform prior because every action is evaluated separately
    cpd_action = create_prior(
        "StudyAction", [1 / 3, 1 / 3, 1 / 3]
    )

    # Conditional probability distributions
    cpd_readiness = create_conditional_cpd(
        "Readiness",
        [
            "Concept1Difficulty",
            "Concept2Difficulty",
            "Concept3Difficulty",
            "Mastery",
        ],
        readiness_probabilities,
    )

    cpd_exam_success = create_conditional_cpd(
        "ExamSuccess",
        [
            "Readiness",
            "DaysRemaining",
            "CurrentStress",
            "StudyAction",
        ],
        exam_success_probabilities,
    )

    cpd_future_stress = create_conditional_cpd(
        "FutureStress",
        [
            "CurrentStress",
            "DaysRemaining",
            "StudyAction",
        ],
        future_stress_probabilities,
    )

    model.add_cpds(
        cpd_concept1,
        cpd_concept2,
        cpd_concept3,
        cpd_mastery,
        cpd_days,
        cpd_stress,
        cpd_action,
        cpd_readiness,
        cpd_exam_success,
        cpd_future_stress,
    )

    model.check_model()

    return model
