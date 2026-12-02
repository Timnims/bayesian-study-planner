"""
Pathfinder - Workload-Aware Scheduling Engine

Extends Bayesian decision-making with available time,
assignment workload, and scheduling constraints.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from model.utility import PASS_REWARD, STRESS_PENALTY
from services.assignment_service import validate_minutes
from services.study_planner import (
    StudyPlanner,
    allocate_study_time,
)


# Calculate available time for exam preparation
def calculate_available_study_time(
    available_minutes,
    homework_minutes=0,
    buffer_minutes=0,
):

    validate_minutes(available_minutes)
    validate_minutes(homework_minutes)
    validate_minutes(buffer_minutes)

    remaining = (
        available_minutes
        - homework_minutes
        - buffer_minutes
    )

    return max(0, remaining)


# Select the highest utility action that fits the time budget
def select_feasible_action(actions, available_minutes):

    validate_minutes(available_minutes)

    feasible_actions = [
        action for action in actions
        if action["duration"] * 60 <= available_minutes
    ]

    if not feasible_actions:
        raise ValueError("No feasible study actions")

    return max(
        feasible_actions,
        key=lambda action: (
            action["expected_utility"],
            -action["duration"],
        ),
    )


class WorkloadAwarePlanner:
    """
    Combines Bayesian recommendations with available
    time and outstanding academic workload.
    """

    # Initialize the workload-aware planner
    def __init__(
        self,
        pass_reward=PASS_REWARD,
        stress_penalty=STRESS_PENALTY,
    ):

        self.planner = StudyPlanner(
            pass_reward=pass_reward,
            stress_penalty=stress_penalty,
        )

    def generate_plan(
        self,
        course_code,
        concepts,
        days_remaining,
        current_stress,
        available_minutes,
        homework_minutes=0,
        buffer_minutes=0,
        unestimated_assignments=None,
    ):
        """
        Generate a study plan constrained by the
        student's available academic time.
        """

        remaining_minutes = calculate_available_study_time(
            available_minutes,
            homework_minutes,
            buffer_minutes,
        )

        unestimated_assignments = list(
            unestimated_assignments or []
        )

        # Generate the original Bayesian study recommendation
        plan = self.planner.generate_plan(
            course_code=course_code,
            concepts=concepts,
            days_remaining=days_remaining,
            current_stress=current_stress,
        )

        analysis = plan["analysis"]

        original_recommendation = (
            analysis["recommended_action"].copy()
        )

        actions = []

        # Determine which study actions are feasible
        for action in analysis["actions"]:

            duration_minutes = action["duration"] * 60

            feasible = duration_minutes <= remaining_minutes

            actions.append({
                **action,
                "feasible": feasible,
                "required_minutes": duration_minutes,
            })

        # Select the highest utility feasible action
        recommendation = select_feasible_action(
            actions,
            remaining_minutes,
        )

        # Allocate study time based on the selected action
        total_minutes = recommendation["duration"] * 60

        study_blocks = allocate_study_time(
            concepts,
            total_minutes,
        )

        # Calculate workload exceeding available time
        overflow_minutes = max(
            0,
            homework_minutes
            + buffer_minutes
            - available_minutes,
        )

        # Determine whether scheduling constraints changed the recommendation
        constrained = (
            original_recommendation["action"]
            != recommendation["action"]
        )

        warnings = []

        if overflow_minutes > 0:

            warnings.append(
                "Homework and buffer time exceed "
                "the available academic time."
            )

        if unestimated_assignments:

            warnings.append(
                "Some assignments do not have workload "
                "estimates. This study plan is provisional."
            )

        # Preserve both constrained and unconstrained results
        analysis["unconstrained_recommendation"] = (
            original_recommendation
        )

        analysis["recommended_action"] = recommendation
        analysis["actions"] = actions

        plan["study_blocks"] = study_blocks
        plan["total_minutes"] = total_minutes

        plan["time_budget"] = {
            "available_minutes": available_minutes,
            "homework_minutes": homework_minutes,
            "buffer_minutes": buffer_minutes,
            "remaining_study_minutes": remaining_minutes,
            "scheduled_study_minutes": total_minutes,
            "unused_minutes": (
                remaining_minutes - total_minutes
            ),
            "overflow_minutes": overflow_minutes,
        }

        plan["constrained"] = constrained

        plan["unestimated_assignments"] = (
            unestimated_assignments
        )

        plan["warnings"] = warnings

        plan["ready_to_schedule"] = (
            overflow_minutes == 0
            and not unestimated_assignments
        )

        plan["explanation"] = self.explain_plan(plan)

        return plan

    def generate_from_assignments(
        self,
        course_code,
        concepts,
        days_remaining,
        current_stress,
        available_minutes,
        assignment_service,
        buffer_minutes=0,
        on_date=None,
    ):
        """
        Generate a study plan using outstanding Canvas
        assignments due today or earlier.

        Future workload is distributed across days
        by the multi-day scheduling engine.
        """

        settings = (
            assignment_service.settings_service.load_settings()
        )

        homework_minutes = 0
        unestimated_assignments = []

        canvas_enabled = settings["canvas_enabled"]

        if canvas_enabled:

            if on_date is None:

                timezone = ZoneInfo(
                    settings["timezone"]
                )

                on_date = datetime.now(timezone).date()

            if type(on_date) is not date:
                raise ValueError("Invalid planning date")

            # Include outstanding homework across all courses
            workload = assignment_service.get_workload(
                mode=settings["estimation_mode"],
                end_date=on_date,
            )

            homework_minutes = workload["total_minutes"]

            unestimated_assignments = workload[
                "unestimated_assignments"
            ]

        plan = self.generate_plan(
            course_code=course_code,
            concepts=concepts,
            days_remaining=days_remaining,
            current_stress=current_stress,
            available_minutes=available_minutes,
            homework_minutes=homework_minutes,
            buffer_minutes=buffer_minutes,
            unestimated_assignments=unestimated_assignments,
        )

        plan["canvas_enabled"] = canvas_enabled

        return plan

    # Explain the final recommendation and its scheduling constraints
    def explain_plan(self, plan):

        analysis = plan["analysis"]

        original = analysis[
            "unconstrained_recommendation"
        ]

        selected = analysis["recommended_action"]

        budget = plan["time_budget"]

        remaining_hours = (
            budget["remaining_study_minutes"] / 60
        )

        if plan["constrained"]:

            explanation = (
                f"{original['action']} has the highest "
                f"unconstrained expected utility, but requires "
                f"{original['duration']} hours. "
                f"Only {remaining_hours:.2f} hours remain "
                f"after accounting for homework and breaks. "
                f"{selected['action']} was selected because "
                f"it has the highest feasible expected utility."
            )

        else:

            explanation = (
                f"{selected['action']} has the highest "
                f"expected utility and fits within the "
                f"available time budget of "
                f"{remaining_hours:.2f} hours."
            )

        if selected["action"] == "Rest":

            explanation += (
                " No exam preparation is scheduled."
            )

            if budget["homework_minutes"] > 0:

                explanation += (
                    " Outstanding homework must still "
                    "be completed."
                )

        if plan["unestimated_assignments"]:

            explanation += (
                " The recommendation is provisional until "
                "all relevant assignments have estimates."
            )

        return explanation
