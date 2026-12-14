"""
Pathfinder - Multi-Day Scheduling Engine

Combines calendar availability, assignment deadlines,
remaining workloads, and Bayesian study recommendations
to generate a multi-day academic schedule.
"""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from services.assignment_service import validate_minutes
from services.calendar_service import (
    calculate_total_available,
    validate_time_range,
)
from services.scheduler import WorkloadAwarePlanner

DEFAULT_TIMEZONE = "America/Vancouver"


def create_manual_availability(
    start_date,
    end_date,
    start_time=time(9, 0),
    end_time=time(17, 0),
    timezone_name=DEFAULT_TIMEZONE,
):
    """
    Generate daily availability without requiring
    a connected Google Calendar account.

    Both the start and end dates are included.
    """

    if end_date < start_date:
        raise ValueError("Invalid availability date range")

    local_timezone = ZoneInfo(timezone_name)

    availability = []
    current_date = start_date

    while current_date <= end_date:

        start = datetime.combine(
            current_date,
            start_time,
            tzinfo=local_timezone,
        )

        end = datetime.combine(
            current_date,
            end_time,
            tzinfo=local_timezone,
        )

        validate_time_range(start, end)

        free_periods = [(start, end)]

        availability.append({
            "date": current_date.isoformat(),
            "timezone": timezone_name,
            "free_periods": free_periods,
            "total_available_minutes": (
                calculate_total_available(free_periods)
            ),
        })

        current_date += timedelta(days=1)

    return availability


# Retrieve availability across multiple Google Calendar days
def create_google_availability(
    calendar_service,
    start_date,
    end_date,
    calendar_ids=None,
    start_time=time(9, 0),
    end_time=time(21, 0),
    timezone_name=DEFAULT_TIMEZONE,
):

    if end_date < start_date:
        raise ValueError("Invalid availability date range")

    availability = []
    current_date = start_date

    while current_date <= end_date:

        daily_availability = (
            calendar_service.get_daily_availability(
                planning_date=current_date,
                start_time=start_time,
                end_time=end_time,
                calendar_ids=calendar_ids,
                timezone_name=timezone_name,
            )
        )

        availability.append(daily_availability)

        current_date += timedelta(days=1)

    return availability


def prepare_availability(availability, timezone_name):
    """
    Validate availability, normalize overlapping periods,
    and organize free scheduling slots by date.
    """

    local_timezone = ZoneInfo(timezone_name)

    days = {}

    for entry in availability:

        planning_date = date.fromisoformat(
            entry["date"]
        )

        if planning_date in days:
            raise ValueError("Duplicate availability date")

        periods = []

        for start, end in entry["free_periods"]:

            validate_time_range(start, end)

            start = start.astimezone(UTC)
            end = end.astimezone(UTC)

            local_start = start.astimezone(local_timezone)
            local_end = end.astimezone(local_timezone)

            day_end = datetime.combine(
                planning_date + timedelta(days=1),
                time.min,
                tzinfo=local_timezone,
            )

            if (
                local_start.date() != planning_date
                or local_end.timestamp() > day_end.timestamp()
            ):

                raise ValueError(
                    "Availability extends outside its date"
                )

            periods.append((start, end))

        # Merge overlapping and adjacent available periods
        periods.sort(key=lambda period: period[0])

        merged = []

        for start, end in periods:

            if merged and start <= merged[-1][1]:

                previous_start, previous_end = merged[-1]

                merged[-1] = (
                    previous_start,
                    max(previous_end, end),
                )

            else:

                merged.append((start, end))

        days[planning_date] = {
            "slots": merged,
            "available_minutes": calculate_total_available(
                merged
            ),
            "buffer_minutes": 0,
            "homework_minutes": 0,
            "events": [],
        }

    return dict(sorted(days.items()))


def reserve_buffer(slots, requested_minutes):
    """
    Reserve unscheduled buffer time from the end of
    the day's available periods.
    """

    validate_minutes(requested_minutes)

    remaining = requested_minutes
    index = len(slots) - 1

    while index >= 0 and remaining > 0:

        start, end = slots[index]

        available = int(
            (end - start).total_seconds() / 60
        )

        reserved = min(available, remaining)

        if reserved > 0:

            new_end = end - timedelta(minutes=reserved)

            remaining -= reserved

            if new_end <= start:

                slots.pop(index)

            else:

                slots[index] = (start, new_end)

        index -= 1

    return requested_minutes - remaining


def allocate_minutes(
    slots,
    requested_minutes,
    deadline=None,
):
    """
    Allocate work into the earliest available slots.

    Work can be divided across multiple free periods.
    An optional deadline prevents late scheduling.
    """

    validate_minutes(requested_minutes)

    if deadline is not None:

        if deadline.tzinfo is None:
            raise ValueError("Deadline must include a timezone")

        deadline = deadline.astimezone(UTC)

    remaining = requested_minutes

    allocated = []
    updated_slots = []

    for start, end in slots:

        if remaining == 0:

            updated_slots.append((start, end))

            continue

        usable_end = end

        if deadline is not None:
            usable_end = min(end, deadline)

        available = max(
            0,
            int(
                (usable_end - start).total_seconds() / 60
            ),
        )

        duration = min(available, remaining)

        if duration == 0:

            updated_slots.append((start, end))

            continue

        allocation_end = start + timedelta(
            minutes=duration
        )

        allocated.append({
            "start": start,
            "end": allocation_end,
            "duration_minutes": duration,
        })

        remaining -= duration

        # Preserve the unused portion of the time slot
        if allocation_end < end:

            updated_slots.append((
                allocation_end,
                end,
            ))

    slots[:] = updated_slots

    return allocated, remaining


class MultiDayScheduler:
    """
    Generates a conflict-free academic schedule by
    combining assignment priorities and Bayesian decisions.
    """

    # Initialize the scheduling engine
    def __init__(self, timezone_name=DEFAULT_TIMEZONE):

        self.timezone_name = timezone_name
        self.local_timezone = ZoneInfo(timezone_name)
        self.planner = WorkloadAwarePlanner()

    # Create a serializable scheduled event
    def create_event(self, allocation, **details):

        return {
            **details,
            "start": allocation["start"].astimezone(
                self.local_timezone
            ).isoformat(),
            "end": allocation["end"].astimezone(
                self.local_timezone
            ).isoformat(),
            "duration_minutes": allocation[
                "duration_minutes"
            ],
        }

    # Schedule outstanding assignments before their deadlines
    def schedule_assignments(
        self,
        days,
        assignment_service,
    ):

        result = {
            "canvas_enabled": False,
            "scheduled_minutes": 0,
            "unestimated_assignments": [],
            "unscheduled_assignments": [],
        }

        if assignment_service is None:
            return result

        settings = (
            assignment_service.settings_service.load_settings()
        )

        if not settings["canvas_enabled"]:
            return result

        result["canvas_enabled"] = True

        mode = settings["estimation_mode"]

        assignments = (
            assignment_service.get_pending_assignments(
                end_date=max(days)
            )
        )

        # Prioritize assignments by deadline
        assignments.sort(
            key=lambda assignment: datetime.fromisoformat(
                assignment["due_datetime"]
            ).timestamp()
        )

        for assignment in assignments:

            remaining = (
                assignment_service.get_remaining_minutes(
                    assignment,
                    mode,
                )
            )

            if remaining is None:

                result["unestimated_assignments"].append(
                    assignment["title"]
                )

                continue

            if remaining == 0:
                continue

            deadline = datetime.fromisoformat(
                assignment["due_datetime"]
            )

            # Distribute assignment work across available days
            for day in days.values():

                if remaining == 0:
                    break

                allocations, remaining = allocate_minutes(
                    day["slots"],
                    remaining,
                    deadline=deadline,
                )

                for allocation in allocations:

                    event = self.create_event(
                        allocation,
                        event_type="Assignment",
                        title=assignment["title"],
                        course_code=assignment["course"],
                        assignment_id=assignment["id"],
                        deadline=assignment["due_datetime"],
                    )

                    day["events"].append(event)

                    minutes = event["duration_minutes"]

                    day["homework_minutes"] += minutes
                    result["scheduled_minutes"] += minutes

            # Report work that cannot fit before its deadline
            if remaining > 0:

                result["unscheduled_assignments"].append({
                    "assignment_id": assignment["id"],
                    "title": assignment["title"],
                    "deadline": assignment["due_datetime"],
                    "remaining_minutes": remaining,
                })

        return result

    def generate_schedule(
        self,
        course_code,
        concepts,
        exam_date,
        current_stress,
        availability,
        assignment_service=None,
        daily_buffer_minutes=60,
    ):
        """
        Generate a multi-day academic schedule.

        Concept mastery and stress remain fixed until the
        student records actual progress and regenerates
        their schedule.
        """

        validate_minutes(daily_buffer_minutes)

        if type(exam_date) is not date:
            raise ValueError("Exam date must be a date")

        days = prepare_availability(
            availability,
            self.timezone_name,
        )

        # Only schedule preparation before the exam date
        days = {
            planning_date: day
            for planning_date, day in days.items()
            if planning_date < exam_date
        }

        if not days:

            raise ValueError(
                "No available planning days before the exam"
            )

        warnings = []

        # Reserve the student's daily buffer time
        for planning_date, day in days.items():

            reserved = reserve_buffer(
                day["slots"],
                daily_buffer_minutes,
            )

            day["buffer_minutes"] = reserved

            if reserved < daily_buffer_minutes:

                warnings.append(
                    f"{planning_date}: Unable to reserve "
                    "the complete daily buffer."
                )

        # Schedule assignments before exam preparation
        workload = self.schedule_assignments(
            days,
            assignment_service,
        )

        daily_plans = []
        all_events = []
        total_study_minutes = 0

        for planning_date, day in days.items():

            days_remaining = (
                exam_date - planning_date
            ).days

            plan = self.planner.generate_plan(
                course_code=course_code,
                concepts=concepts,
                days_remaining=days_remaining,
                current_stress=current_stress,
                available_minutes=day["available_minutes"],
                homework_minutes=day["homework_minutes"],
                buffer_minutes=day["buffer_minutes"],
                unestimated_assignments=workload[
                    "unestimated_assignments"
                ],
            )

            recommendation = plan["analysis"][
                "recommended_action"
            ]

            # Allocate study blocks to the remaining free slots
            for block in plan["study_blocks"]:

                allocations, remaining = allocate_minutes(
                    day["slots"],
                    block["duration_minutes"],
                )

                if remaining > 0:

                    raise RuntimeError(
                        "Study recommendation exceeded "
                        "available scheduling capacity"
                    )

                for allocation in allocations:

                    event = self.create_event(
                        allocation,
                        event_type="Study",
                        title=f"Study: {block['concept']}",
                        course_code=course_code,
                        concept=block["concept"],
                        action=recommendation["action"],
                    )

                    day["events"].append(event)

                    total_study_minutes += event[
                        "duration_minutes"
                    ]

            day["events"].sort(
                key=lambda event: datetime.fromisoformat(
                    event["start"]
                ).timestamp()
            )

            daily_plans.append({
                "date": planning_date.isoformat(),
                "days_remaining": days_remaining,
                "available_minutes": day["available_minutes"],
                "homework_minutes": day["homework_minutes"],
                "buffer_minutes": day["buffer_minutes"],
                "study_minutes": plan["total_minutes"],
                "unused_minutes": calculate_total_available(
                    day["slots"]
                ),
                "recommended_action": recommendation[
                    "action"
                ],
                "unconstrained_action": plan["analysis"][
                    "unconstrained_recommendation"
                ]["action"],
                "expected_utility": recommendation[
                    "expected_utility"
                ],
                "pass_probability": recommendation[
                    "pass_probability"
                ],
                "high_stress_probability": recommendation[
                    "high_stress_probability"
                ],
                "constrained": plan["constrained"],
                "explanation": plan["explanation"],
                "events": day["events"],
            })

            all_events.extend(day["events"])

        if workload["unestimated_assignments"]:

            warnings.append(
                "Some assignments require workload estimates."
            )

        if workload["unscheduled_assignments"]:

            warnings.append(
                "Some assignment workloads could not "
                "be scheduled before their deadlines."
            )

        return {
            "course_code": course_code,
            "exam_date": exam_date.isoformat(),
            "timezone": self.timezone_name,
            "start_date": min(days).isoformat(),
            "end_date": max(days).isoformat(),
            "canvas_enabled": workload["canvas_enabled"],
            "days_planned": len(days),
            "total_available_minutes": sum(
                day["available_minutes"]
                for day in days.values()
            ),
            "total_homework_minutes": workload[
                "scheduled_minutes"
            ],
            "total_study_minutes": total_study_minutes,
            "total_buffer_minutes": sum(
                day["buffer_minutes"]
                for day in days.values()
            ),
            "total_unused_minutes": sum(
                day["unused_minutes"]
                for day in daily_plans
            ),
            "unestimated_assignments": workload[
                "unestimated_assignments"
            ],
            "unscheduled_assignments": workload[
                "unscheduled_assignments"
            ],
            "daily_plans": daily_plans,
            "events": all_events,
            "warnings": warnings,
            "ready_to_schedule": not warnings,
        }


def validate_schedule(schedule):
    """
    Verify that scheduled events do not overlap,
    have correct durations, and respect assignment deadlines.
    """

    events = sorted(
        schedule["events"],
        key=lambda event: datetime.fromisoformat(
            event["start"]
        ).timestamp(),
    )

    previous_end = None

    for event in events:

        start = datetime.fromisoformat(event["start"])
        end = datetime.fromisoformat(event["end"])

        validate_time_range(start, end)

        if (
            previous_end is not None
            and start.timestamp() < previous_end.timestamp()
        ):

            raise ValueError("Overlapping scheduled events")

        actual_minutes = (
            end.timestamp() - start.timestamp()
        ) / 60

        if actual_minutes != event["duration_minutes"]:

            raise ValueError("Incorrect event duration")

        if event["event_type"] == "Assignment":

            deadline = datetime.fromisoformat(
                event["deadline"]
            )

            if end.timestamp() > deadline.timestamp():

                raise ValueError(
                    "Assignment scheduled after deadline"
                )

        previous_end = end

    return True
