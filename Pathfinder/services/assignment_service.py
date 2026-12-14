"""
Pathfinder - Assignment Management Service

Manages imported Canvas assignments, workload estimates,
manual overrides, completion status, and remaining work.
"""

import re
from datetime import datetime, time
from pathlib import Path

from services.canvas_service import CanvasService
from services.data_service import DATA_DIR, DataService
from services.settings_service import SettingsService

# Calendar categories considered academic workload
ASSIGNMENT_CATEGORIES = {
    "Assignment",
    "Project",
    "Lab",
    "Quiz",
    "Discussion",
}


# Convert Canvas course identifiers into readable course codes
def normalize_course_code(course):

    match = re.search(
        r"\b([A-Z]{2,8})(?:_[OV])?\s+(\d{3}[A-Z]?)\b",
        course,
        re.IGNORECASE,
    )

    if match:
        return f"{match.group(1)} {match.group(2)}".upper()

    return course


# Validate a workload duration
def validate_minutes(minutes):

    if type(minutes) is not int or minutes < 0:
        raise ValueError(
            "Duration must be a non-negative integer"
        )


# Determine the deadline of an imported event
def get_due_datetime(event):

    deadline = datetime.fromisoformat(
        event["start_datetime"]
    )

    # Treat all-day assignments as due by the end of the day
    if event["all_day"]:

        deadline = datetime.combine(
            deadline.date(),
            time(23, 59, 59),
            tzinfo=deadline.tzinfo,
        )

    return deadline.isoformat()


# Convert a Canvas event into an assignment
def create_assignment(event):

    return {
        "id": event["id"],
        "title": event["title"],
        "course": normalize_course_code(event["course"]),
        "category": event["category"],
        "description": event["description"],
        "due_datetime": get_due_datetime(event),
        "all_day": event["all_day"],
        "manual_minutes": None,
        "ai_minutes": None,
        "manual_override": False,
        "worked_minutes": 0,
        "completed": False,
        "excluded": False,
        "active": True,
        "source": "Canvas",
    }


class AssignmentService:
    """
    Manages assignment storage, Canvas synchronization,
    workload estimates, and assignment progress.
    """

    # Initialize assignment storage
    def __init__(self, data_dir=DATA_DIR):

        self.data_dir = Path(data_dir)

        self.data_service = DataService(self.data_dir)
        self.settings_service = SettingsService(self.data_dir)

        self.assignments_file = (
            self.data_dir / "assignments.json"
        )

    # Load all stored assignments
    def load_assignments(self):

        return self.data_service.load_json(
            self.assignments_file
        )

    # Save the assignment collection
    def save_assignments(self, assignments):

        self.data_service.save_json(
            self.assignments_file,
            assignments,
        )

    # Retrieve an individual assignment
    def get_assignment(self, assignment_id):

        for assignment in self.load_assignments():

            if assignment["id"] == assignment_id:
                return assignment

        raise ValueError(
            f"Assignment not found: {assignment_id}"
        )

    def sync_events(self, events):
        """
        Synchronize assignments from a complete calendar feed.

        Existing workload estimates and completion information
        are preserved when Canvas event information changes.
        """

        assignments = {
            assignment["id"]: assignment
            for assignment in self.load_assignments()
        }

        imported = 0
        updated = 0
        seen_ids = set()

        for event in events:

            if event["category"] not in ASSIGNMENT_CATEGORIES:
                continue

            assignment_id = event["id"]
            seen_ids.add(assignment_id)

            new_assignment = create_assignment(event)

            if assignment_id in assignments:

                existing = assignments[assignment_id]

                # Update Canvas information without overwriting local progress
                for field in [
                    "title",
                    "course",
                    "category",
                    "description",
                    "due_datetime",
                    "all_day",
                ]:

                    existing[field] = new_assignment[field]

                existing["active"] = True

                updated += 1

            else:

                assignments[assignment_id] = new_assignment

                imported += 1

        inactive = 0

        # Retain assignments removed from the feed but mark them inactive
        for assignment_id, assignment in assignments.items():

            if assignment_id not in seen_ids:

                assignment["active"] = False

                inactive += 1

        results = sorted(
            assignments.values(),
            key=lambda assignment: datetime.fromisoformat(
                assignment["due_datetime"]
            ),
        )

        self.save_assignments(results)

        return {
            "imported": imported,
            "updated": updated,
            "inactive": inactive,
            "total": len(results),
        }

    # Synchronize assignments using the configured Canvas feed
    def sync_from_canvas(self):

        settings = self.settings_service.load_settings()

        if not settings["canvas_enabled"]:
            raise ValueError("Canvas Sync is disabled")

        canvas = CanvasService(
            feed_url=settings["canvas_feed_url"],
            timezone=settings["timezone"],
        )

        # Retrieve the complete feed before updating stored data
        events = canvas.get_events()

        return self.sync_events(events)

    # Update selected fields of an assignment
    def update_assignment(self, assignment_id, **changes):

        assignments = self.load_assignments()

        for assignment in assignments:

            if assignment["id"] == assignment_id:

                assignment.update(changes)

                self.save_assignments(assignments)

                return assignment

        raise ValueError(
            f"Assignment not found: {assignment_id}"
        )

    # Save the student's chosen workload duration
    def set_manual_estimate(
        self,
        assignment_id,
        minutes,
        override_ai=True,
    ):

        validate_minutes(minutes)

        return self.update_assignment(
            assignment_id,
            manual_minutes=minutes,
            manual_override=override_ai,
        )

    # Save an AI-generated workload estimate
    def set_ai_estimate(self, assignment_id, minutes):

        validate_minutes(minutes)

        return self.update_assignment(
            assignment_id,
            ai_minutes=minutes,
        )

    # Enable or disable an individual manual override
    def set_manual_override(self, assignment_id, enabled):

        if not isinstance(enabled, bool):
            raise ValueError("Override must be a boolean")  # noqa: TRY004

        assignment = self.get_assignment(assignment_id)

        if enabled and assignment["manual_minutes"] is None:
            raise ValueError("No manual estimate available")

        return self.update_assignment(
            assignment_id,
            manual_override=enabled,
        )

    # Retrieve the appropriate estimate for the selected mode
    def get_estimate(self, assignment, mode=None):

        if mode is None:
            mode = self.settings_service.get_estimation_mode()

        if mode == "manual":
            return assignment["manual_minutes"]

        if mode == "ai":

            if assignment["manual_override"]:
                return assignment["manual_minutes"]

            if assignment["ai_minutes"] is not None:
                return assignment["ai_minutes"]

            # Fall back to an existing manual estimate
            return assignment["manual_minutes"]

        raise ValueError("Invalid estimation mode")

    # Record additional time spent working on an assignment
    def record_work(self, assignment_id, minutes):

        validate_minutes(minutes)

        assignment = self.get_assignment(assignment_id)

        if assignment["completed"]:
            raise ValueError("Assignment is already completed")

        worked_minutes = assignment["worked_minutes"] + minutes

        return self.update_assignment(
            assignment_id,
            worked_minutes=worked_minutes,
        )

    # Mark an assignment as completed or incomplete
    def mark_completed(self, assignment_id, completed=True):

        if not isinstance(completed, bool):
            raise ValueError("Completion status must be a boolean")  # noqa: TRY004

        return self.update_assignment(
            assignment_id,
            completed=completed,
        )

    # Include or exclude an assignment from scheduling
    def set_excluded(self, assignment_id, excluded=True):

        if not isinstance(excluded, bool):
            raise ValueError("Excluded must be a boolean")  # noqa: TRY004

        return self.update_assignment(
            assignment_id,
            excluded=excluded,
        )

    def bulk_update_status(self, assignment_ids, field, value):
        """Validate the entire selection and save changed statuses together."""

        if field not in ("completed", "excluded") or not isinstance(value, bool):
            raise ValueError("Invalid assignment status")

        if isinstance(assignment_ids, str):
            raise ValueError("Expected a collection of assignment IDs")

        selected = set(assignment_ids)

        if not selected:
            raise ValueError("Select at least one assignment")

        assignments = self.load_assignments()
        targets = [
            assignment for assignment in assignments
            if assignment["active"] and assignment["id"] in selected
        ]

        if {item["id"] for item in targets} != selected:
            raise ValueError("Some selected assignments are no longer available")

        changed = 0

        for assignment in targets:
            if assignment[field] != value:
                assignment[field] = value
                changed += 1

        if changed:
            self.save_assignments(assignments)

        return changed

    # Calculate the remaining assignment workload
    def get_remaining_minutes(self, assignment, mode=None):

        if (
            assignment["completed"]
            or assignment["excluded"]
            or not assignment["active"]
        ):
            return 0

        estimate = self.get_estimate(
            assignment,
            mode,
        )

        # An unknown workload is not equivalent to zero
        if estimate is None:
            return None

        return max(
            0,
            estimate - assignment["worked_minutes"],
        )

    # Retrieve pending assignments through a selected date
    def get_pending_assignments(self, end_date=None):

        pending = []

        for assignment in self.load_assignments():

            if (
                assignment["completed"]
                or assignment["excluded"]
                or not assignment["active"]
            ):
                continue

            due_date = datetime.fromisoformat(
                assignment["due_datetime"]
            ).date()

            if end_date is not None and due_date > end_date:
                continue

            pending.append(assignment)

        return sorted(
            pending,
            key=lambda assignment: datetime.fromisoformat(
                assignment["due_datetime"]
            ),
        )

    # Calculate the outstanding academic workload
    def get_workload(self, mode=None, end_date=None):

        assignments = self.get_pending_assignments(
            end_date=end_date,
        )

        total_minutes = 0
        unestimated = []

        for assignment in assignments:

            remaining = self.get_remaining_minutes(
                assignment,
                mode,
            )

            if remaining is None:
                unestimated.append(assignment["title"])

            else:
                total_minutes += remaining

        return {
            "assignment_count": len(assignments),
            "total_minutes": total_minutes,
            "total_hours": total_minutes / 60,
            "unestimated_assignments": unestimated,
        }
