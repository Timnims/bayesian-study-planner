"""
Pathfinder - Expected Utility Engine

Evaluates the expected utility of different study actions
using the predicted probabilities from the Bayesian network.
"""

from math import isfinite

from model.inference import StudyInference

# Default utility weights
PASS_REWARD = 100
STRESS_PENALTY = 35


# Study duration in hours for each available action
ACTION_DURATION = {
    "Intensive": 5,
    "Review": 1,
    "Rest": 0,
}


# Calculate the expected utility of a study action
def calculate_expected_utility(
    pass_probability,
    high_stress_probability,
    pass_reward=PASS_REWARD,
    stress_penalty=STRESS_PENALTY,
):

    # Validate probabilities
    if not 0 <= pass_probability <= 1:
        raise ValueError("Invalid pass probability")

    if not 0 <= high_stress_probability <= 1:
        raise ValueError("Invalid stress probability")

    # Validate utility weights
    if not isfinite(pass_reward) or pass_reward <= 0:
        raise ValueError("Pass reward must be positive and finite")

    if not isfinite(stress_penalty) or stress_penalty < 0:
        raise ValueError("Stress penalty must be non-negative and finite")

    expected_reward = pass_reward * pass_probability
    expected_penalty = stress_penalty * high_stress_probability

    return expected_reward - expected_penalty


class StudyDecisionEngine:
    """
    Combines Bayesian inference with expected utility
    to determine the optimal study action.
    """

    # Initialize the decision engine
    def __init__(
        self,
        pass_reward=PASS_REWARD,
        stress_penalty=STRESS_PENALTY,
    ):

        self.inference = StudyInference()

        self.pass_reward = pass_reward
        self.stress_penalty = stress_penalty

    # Evaluate and rank every available study action
    def evaluate_actions(self, evidence):

        predictions = self.inference.evaluate_all_actions(evidence)

        results = []

        for prediction in predictions:

            action = prediction["action"]

            utility = calculate_expected_utility(
                pass_probability=prediction["pass_probability"],
                high_stress_probability=prediction["high_stress_probability"],
                pass_reward=self.pass_reward,
                stress_penalty=self.stress_penalty,
            )

            results.append({
                **prediction,
                "duration": ACTION_DURATION[action],
                "expected_utility": utility,
            })

        # Rank by utility, preferring shorter sessions in a tie
        results.sort(
            key=lambda result: (
                result["expected_utility"],
                -result["duration"],
            ),
            reverse=True,
        )

        return results

    # Return the action with the highest expected utility
    def recommend_action(self, evidence):

        results = self.evaluate_actions(evidence)

        return results[0]

    # Return a complete analysis of the student's situation
    def analyze_student(self, evidence):

        readiness = self.inference.get_readiness(evidence)
        actions = self.evaluate_actions(evidence)

        return {
            "evidence": evidence.copy(),
            "readiness": readiness,
            "actions": actions,
            "recommended_action": actions[0],
            "pass_reward": self.pass_reward,
            "stress_penalty": self.stress_penalty,
        }
