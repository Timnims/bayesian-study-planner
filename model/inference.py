"""
Pathfinder - Bayesian Inference Engine

Uses variable elimination to predict exam readiness,
exam success, and future stress for different study actions.
"""

from pgmpy.inference import VariableElimination

from model.bayesian_network import STATES, build_model

# Available study actions
ACTIONS = ["Intensive", "Review", "Rest"]


# Required student evidence variables
EVIDENCE_VARIABLES = [
    "Concept1Difficulty",
    "Concept2Difficulty",
    "Concept3Difficulty",
    "Mastery",
    "DaysRemaining",
    "CurrentStress",
]


class StudyInference:
    """
    Performs probabilistic inference on the Bayesian study model.
    """

    # Initialize the Bayesian network and inference engine
    def __init__(self):

        self.model = build_model()
        self.inference = VariableElimination(self.model)

    # Check that student evidence is complete and valid
    def validate_evidence(self, evidence):

        for variable in EVIDENCE_VARIABLES:

            if variable not in evidence:
                raise ValueError(
                    f"Missing evidence: {variable}"
                )

            if evidence[variable] not in STATES[variable]:
                raise ValueError(
                    f"Invalid state for {variable}: "
                    f"{evidence[variable]}"
                )

        for variable in evidence:

            if variable not in EVIDENCE_VARIABLES:
                raise ValueError(
                    f"Unexpected evidence: {variable}"
                )

    # Return the probability distribution of exam readiness
    def get_readiness(self, evidence):

        self.validate_evidence(evidence)

        result = self.inference.query(
            variables=["Readiness"],
            evidence=evidence,
            show_progress=False,
        )

        return {
            state: float(result.get_value(Readiness=state))
            for state in STATES["Readiness"]
        }

    def predict_action(self, evidence, action):
        """
        Predict exam success and future stress
        for a particular study action.
        """

        self.validate_evidence(evidence)

        if action not in ACTIONS:
            raise ValueError(f"Invalid study action: {action}")

        # Copy evidence to preserve the original dictionary
        action_evidence = evidence.copy()
        action_evidence["StudyAction"] = action

        exam_result = self.inference.query(
            variables=["ExamSuccess"],
            evidence=action_evidence,
            show_progress=False,
        )

        stress_result = self.inference.query(
            variables=["FutureStress"],
            evidence=action_evidence,
            show_progress=False,
        )

        return {
            "action": action,
            "pass_probability": float(
                exam_result.get_value(ExamSuccess="Pass")
            ),
            "fail_probability": float(
                exam_result.get_value(ExamSuccess="Fail")
            ),
            "low_stress_probability": float(
                stress_result.get_value(FutureStress="Low")
            ),
            "high_stress_probability": float(
                stress_result.get_value(FutureStress="High")
            ),
        }

    # Predict outcomes for every available study action
    def evaluate_all_actions(self, evidence):

        return [
            self.predict_action(evidence, action)
            for action in ACTIONS
        ]
