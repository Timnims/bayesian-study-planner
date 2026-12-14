"""
Pathfinder - Main Application

Interactive Streamlit application for Bayesian academic
planning, exam management, scheduling, and simulation.
"""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from model.utility import StudyDecisionEngine
from services.assignment_service import AssignmentService
from services.calendar_service import publish_schedule
from services.data_service import DataService
from services.focus_timer import FocusTimer, format_countdown
from services.multi_day_scheduler import (
    MultiDayScheduler,
    create_google_availability,
    create_manual_availability,
    validate_schedule,
)
from services.scheduler import WorkloadAwarePlanner
from services.settings_service import SettingsService
from services.study_planner import build_evidence
from simulation.profiles import get_profile
from simulation.simulator import StudentSimulator

# Application configuration
st.set_page_config(
    page_title="Pathfinder",
    page_icon="🧭",
    layout="wide",
    initial_sidebar_state="expanded",
)


# Initialize application services
data_service = DataService()

settings_service = SettingsService()

assignment_service = AssignmentService()

settings = settings_service.load_settings()

local_timezone = ZoneInfo(settings["timezone"])

TODAY = datetime.now(local_timezone).date()


# Application styling
st.markdown(
    """
    <style>

        [data-testid="stSidebar"] {
            border-right: 1px solid rgba(128, 128, 128, 0.2);
        }

        div.stButton > button {
            border-radius: 8px;
        }

        h1 {
            letter-spacing: -1px;
        }

        /* Sidebar navigation tabs */

        [data-testid="stSidebar"] .stButton button {
            justify-content: flex-start;
            text-align: left;
            border-radius: 8px;
            min-height: 48px;
            padding: 10px 14px;
            font-size: 1rem;
            font-weight: 500;
            transition: background-color 0.15s ease;
        }

        [data-testid="stSidebar"] .stButton button[kind="primary"] {
            background-color: rgba(59, 130, 246, 0.18);
            color: #60a5fa;
            border: 1px solid rgba(59, 130, 246, 0.25);
        }

        [data-testid="stSidebar"] .stButton button[kind="tertiary"] {
            background-color: transparent;
            border: 1px solid transparent;
        }

        [data-testid="stSidebar"] .stButton button:hover {
            background-color: rgba(59, 130, 246, 0.1);
            color: #60a5fa;
        }

        [data-testid="stSidebar"] .stButton button p {
            text-align: left;
        }

        
        /* Global readability improvements */

        .block-container {
            max-width: 1400px;
            padding-top: 2rem;
            padding-bottom: 3rem;
            padding-left: 2.5rem;
            padding-right: 2.5rem;
        }

        /* Reduce excessive spacing around dividers */

        hr {
            margin-top: 1rem !important;
            margin-bottom: 1rem !important;
        }

        /* Improve input labels */

        [data-testid="stWidgetLabel"] p {
            font-size: 1rem;
            font-weight: 500;
        }

        /* Improve button readability */

        .stButton button,
        .stFormSubmitButton button {
            font-size: 1rem;
            font-weight: 500;
            min-height: 44px;
        }

        /* Improve caption readability */

        [data-testid="stCaptionContainer"] p {
            font-size: 0.9rem;
            line-height: 1.5;
        }

        /* Improve sidebar navigation spacing */

        [data-testid="stSidebar"] .stButton button {
            min-height: 48px;
        }

        /* Metric card appearance */

        [data-testid="stMetric"] {
            background-color: #151F2E;
            border: 1px solid #2C3A50;
            border-radius: 12px;
            padding: 20px;
        }

        /* Hide native slider endpoint labels on the Dashboard */

        [class*="st-key-dashboard_mastery_"] [data-testid="stTickBar"],
        [class*="st-key-dashboard_mastery_"] [data-testid="stSliderTickBar"] {
            display: none !important;
        }
        </style>
        """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------
# Shared Interface Components
# ---------------------------------------------------------


# Display the Google Calendar publishing interface
def display_schedule_publishing(schedule):

    st.divider()

    st.subheader("Add to Google Calendar")

    calendar = st.session_state.get(
        "google_calendar_service"
    )

    # Require a connected Google Calendar account
    if calendar is None:

        st.caption(
            "Connect Google Calendar to add your "
            "study schedule to your calendar."
        )

        st.button(
            "Connect Google Calendar",
            icon=":material/calendar_month:",
            on_click=navigate_to,
            args=("Settings",),
            key="schedule_connect_calendar",
        )

        return

    # Prevent publishing incomplete schedules
    if not schedule["ready_to_schedule"]:

        st.warning(
            "Resolve the scheduling warnings above "
            "before adding this schedule to Google Calendar."
        )

        return

    if not schedule["events"]:

        st.info(
            "There are no activities to add to your calendar."
        )

        return

    with st.container(border=True):

        st.markdown(
            "**Publish your study schedule**"
        )

        st.write(
            "Your study sessions and assignments will "
            "be added to a separate Pathfinder calendar."
        )

        columns = st.columns(3)

        columns[0].metric(
            "Study Time",
            format_duration(
                schedule["total_study_minutes"]
            ),
        )

        columns[1].metric(
            "Homework",
            format_duration(
                schedule["total_homework_minutes"]
            ),
        )

        columns[2].metric(
            "Activities",
            len(schedule["events"]),
        )

        st.caption(
            "Pathfinder checks for calendar conflicts "
            "before publishing. Existing events will "
            "not be modified or deleted."
        )

        revision = st.session_state.get(
            "schedule_revision", 0
        )

        # Require approval for the current schedule
        with st.form(
            f"publish_schedule_form_{revision}",
            clear_on_submit=True,
        ):

            approved = st.checkbox(
                "I have reviewed this schedule."
            )

            submitted = st.form_submit_button(
                "Add to Google Calendar",
                icon=":material/calendar_add_on:",
                type="primary",
            )

        if submitted:

            if not approved:

                st.warning(
                    "Please review and approve "
                    "your schedule first."
                )

                return

            st.session_state.pop(
                "multi_day_publish_result",
                None,
            )

            try:

                with st.spinner(
                    "Checking conflicts and publishing schedule..."
                ):

                    result = publish_schedule(
                        calendar_service=calendar,
                        schedule=schedule,
                        approved=True,
                    )

                st.session_state[
                    "multi_day_publish_result"
                ] = result

            except (ValueError, RuntimeError) as error:

                st.error(str(error))

                return

            except Exception:  # noqa: BLE001

                st.error(
                    "Unable to publish the schedule. "
                    "Check your Google Calendar permissions "
                    "or reconnect your account in Settings."
                )

                return

        # Display the publishing result
        result = st.session_state.get(
            "multi_day_publish_result"
        )

        if result is not None:

            if result["success"]:

                if result["created"] > 0:

                    st.success(
                        f"{result['created']} activities "
                        "added to Google Calendar."
                    )

                else:

                    st.success(
                        "This schedule is already "
                        "in your Google Calendar."
                    )

                if result["skipped"] > 0:

                    st.caption(
                        f"{result['skipped']} existing "
                        "activities were not duplicated."
                    )

            else:

                st.warning(
                    f"{result['created']} activities added. "
                    f"{result['failed']} activities could "
                    "not be confirmed as published. "
                    "Check your calendar before retrying."
                )

            st.link_button(
                "Open Google Calendar",
                "https://calendar.google.com/",
                icon=":material/open_in_new:",
            )


def remembered_selectbox(label, options, key, help_text=None):
    """Restore the last choice after navigation if it is still available."""

    previous = st.session_state.get(f"last_{key}")
    selected = st.selectbox(
        label,
        options,
        index=options.index(previous) if previous in options else 0,
        key=key,
        help=help_text,
    )
    st.session_state[f"last_{key}"] = selected
    return selected


# Select manual or Google Calendar availability
def select_availability_source(key):

    connected = st.session_state.get(
        "google_calendar_service"
    ) is not None

    options = (
        ["Google Calendar", "Manual"]
        if connected
        else ["Manual"]
    )

    source = remembered_selectbox(
        "Availability Source",
        options,
        key=key,
        help_text=(
            "Google Calendar uses your existing commitments. "
            "Manual allows you to enter your own availability."
        ),
    )

    if source == "Google Calendar":

        st.caption(
            "Pathfinder will plan around commitments "
            "in your primary Google Calendar."
        )

    return source


# Retrieve future scheduling availability
def get_planning_availability(
    source,
    start_date,
    end_date,
    start_time,
    end_time,
    lead_minutes=0,
):

    if end_time <= start_time:

        raise ValueError(
            "End time must follow start time."
        )

    if source == "Google Calendar":

        calendar = st.session_state.get(
            "google_calendar_service"
        )

        if calendar is None:

            raise RuntimeError(
                "Google Calendar is not connected."
            )

        try:

            availability = create_google_availability(
                calendar_service=calendar,
                start_date=start_date,
                end_date=end_date,
                calendar_ids=["primary"],
                start_time=start_time,
                end_time=end_time,
                timezone_name=settings["timezone"],
            )

        except Exception:  # noqa: BLE001

            raise RuntimeError(
                "Unable to retrieve Google Calendar availability. "
                "Reconnect your calendar or select Manual."
            ) from None

    else:

        availability = create_manual_availability(
            start_date=start_date,
            end_date=end_date,
            start_time=start_time,
            end_time=end_time,
            timezone_name=settings["timezone"],
        )

    # Remove elapsed time and align slots to whole minutes
    now = datetime.now(UTC) + timedelta(
        minutes=lead_minutes
    )
    for entry in availability:

        future_periods = []

        for start, end in entry["free_periods"]:

            start = max(
                start.astimezone(UTC),
                now,
            )

            end = end.astimezone(UTC)

            if start.second or start.microsecond:

                start = start.replace(
                    second=0,
                    microsecond=0,
                ) + timedelta(minutes=1)

            end = end.replace(
                second=0,
                microsecond=0,
            )

            if start < end:

                future_periods.append((
                    start.astimezone(local_timezone),
                    end.astimezone(local_timezone),
                ))

        entry["free_periods"] = future_periods

        entry["total_available_minutes"] = sum(
            int(
                (end.timestamp() - start.timestamp()) / 60
            )
            for start, end in future_periods
        )

    return availability


# Convert minutes into a readable duration
def format_duration(minutes):

    hours, remaining = divmod(int(minutes), 60)

    parts = []

    if hours:

        parts.append(
            f"{hours} hour" if hours == 1
            else f"{hours} hours"
        )

    if remaining:

        parts.append(f"{remaining} min")

    return " ".join(parts) if parts else "0 min"


# Display charts without zooming or dragging
def display_static_chart(figure):

    figure.update_layout(
        dragmode=False,
        paper_bgcolor="#0E1420",
        plot_bgcolor="#0E1420",
        font=dict(  # noqa: C408
            color="#F1F5F9",
            size=16,
        ),
    )

    figure.update_xaxes(fixedrange=True)
    figure.update_yaxes(fixedrange=True)

    st.plotly_chart(
        figure,
        width="stretch",
        theme=None,
        config={
            "staticPlot": True,
            "scrollZoom": False,
            "displayModeBar": False,
        },
    )


# Format dates consistently throughout Pathfinder
def format_date(value):

    if isinstance(value, str):

        value = date.fromisoformat(value)

    return (
        f"{value:%A, %B} "
        f"{value.day}, "
        f"{value.year}"
    )

# Display a page heading
def page_heading(title, description):

    st.title(title)

    st.caption(description)

    st.divider()


# Calculate the number of days before an exam
def get_days_remaining(course):

    exam_date = date.fromisoformat(
        course["exam_date"]
    )

    return (exam_date - TODAY).days


# Calculate the average mastery of a course
def get_average_mastery(course):

    return sum(
        concept["mastery"]
        for concept in course["concepts"]
    ) / len(course["concepts"])


# Retrieve courses ordered by exam date
def get_courses():

    return sorted(
        data_service.load_courses(),
        key=lambda course: course["exam_date"],
    )


# Allow the student to select a course
def select_course(key, upcoming_only=False):

    courses = get_courses()

    if upcoming_only:

        courses = [
            course for course in courses
            if get_days_remaining(course) > 0
        ]

    if not courses:

        st.info(
            "No eligible courses are available. "
            "Add a course in Courses & Exams."
        )

        return None

    course_codes = [
        course["course_code"]
        for course in courses
    ]

    selected_code = remembered_selectbox(
        "Select course",
        course_codes,
        key=key,
    )

    return next(
        course for course in courses
        if course["course_code"] == selected_code
    )


# Display mastery progress for each concept
def display_mastery(concepts):

    for concept in concepts:

        left, right = st.columns([4, 1])

        left.markdown(
            f"**{concept['name']}**"
        )

        right.markdown(
            f"**{concept['mastery']:.0f}%**"
        )

        st.progress(
            concept["mastery"] / 100,
            text=f"Difficulty: {concept['difficulty']}",
        )


# Display Bayesian action comparisons
def display_action_analysis(analysis):

    recommendation = analysis["recommended_action"]

    columns = st.columns(3)

    columns[0].metric(
        "Recommended Action",
        recommendation["action"],
    )

    columns[1].metric(
        "Pass Probability",
        f"{recommendation['pass_probability']:.1%}",
    )

    columns[2].metric(
        "High Stress Probability",
        f"{recommendation['high_stress_probability']:.1%}",
    )

    rows = []

    for action in analysis["actions"]:

        row = {
            "Action": action["action"],
            "Duration (hours)": action["duration"],
            "Pass Probability": (
                f"{action['pass_probability']:.1%}"
            ),
            "High Stress Probability": (
                f"{action['high_stress_probability']:.1%}"
            ),
            "Expected Utility": round(
                action["expected_utility"],
                2,
            ),
        }

        if "feasible" in action:

            row["Feasible"] = (
                "Yes" if action["feasible"] else "No"
            )

        rows.append(row)

    dataframe = pd.DataFrame(rows)

    st.dataframe(
        dataframe,
        hide_index=True,
        width="stretch",
    )

    st.subheader("Expected Utility Comparison")

    figure = px.bar(
        dataframe,
        x="Action",
        y="Expected Utility",
        text="Expected Utility",
        color_discrete_sequence=["#3B82F6"],
    )

    figure.update_layout(height=300)

    figure.update_traces(
        textposition="auto",
        texttemplate="%{text:.2f}",
    )

    display_static_chart(figure)


# ---------------------------------------------------------
# Dashboard
# ---------------------------------------------------------

# Automatically save mastery changes
def save_dashboard_mastery(course_code, concept_name, slider_key):

    mastery = st.session_state[slider_key]

    try:

        course = data_service.get_course(course_code)

        for concept in course["concepts"]:

            if concept["name"] == concept_name:

                concept["mastery"] = mastery

                break

        data_service.save_course(course)

        st.toast(
            "Mastery saved",
            icon=":material/check_circle:",
        )

    except (ValueError, OSError) as error:

        st.error(f"Unable to save mastery: {error}")


# Display editable mastery sliders
def display_editable_mastery(course):

    st.subheader("Concept Mastery")

    for concept in course["concepts"]:

        slider_key = (
            f"dashboard_mastery_"
            f"{course['course_code']}_"
            f"{concept['name']}"
        )

        st.markdown(f"**{concept['name']}**")

        st.caption(
            f"Difficulty: {concept['difficulty']}"
        )

        left, middle, right = st.columns(
            [1, 20, 1],
            vertical_alignment="center",
        )

        left.caption("0%")

        middle.slider(
            label=concept["name"],
            min_value=0,
            max_value=100,
            value=int(round(concept["mastery"])),  # noqa: RUF046
            step=1,
            key=slider_key,
            label_visibility="collapsed",
            on_change=save_dashboard_mastery,
            args=(
                course["course_code"],
                concept["name"],
                slider_key,
            ),
        )

        right.caption("100%")


def dashboard_page():

    page_heading(
        "Dashboard",
        "Your academic progress and upcoming priorities.",
    )

    courses = get_courses()

    upcoming = [
        course for course in courses
        if get_days_remaining(course) >= 0
    ]

    total_concepts = sum(
        len(course["concepts"])
        for course in courses
    )

    average_mastery = 0

    if total_concepts:

        average_mastery = sum(
            concept["mastery"]
            for course in courses
            for concept in course["concepts"]
        ) / total_concepts

    columns = st.columns(3)

    columns[0].metric(
        "Active Courses",
        len(upcoming),
    )

    columns[1].metric(
        "Upcoming Exams",
        len(upcoming),
    )

    columns[2].metric(
        "Average Mastery",
        f"{average_mastery:.1f}%"
        if total_concepts else "—",
    )


    if not courses:

        st.info(
            "Add your first course to begin using Pathfinder."
        )

        if st.button("Load fictional demo course"):

            data_service.initialize_demo_data()

            st.rerun()

        return

    st.subheader("Upcoming Exams")

    if not upcoming:

        st.info("There are no upcoming exams.")

    for course in upcoming:

        with st.container(border=True):

            left, right = st.columns([3, 1])

            left.subheader(
                course["course_code"]
            )

            left.write(
                course["course_name"]
            )

            left.caption(
                course["exam_name"]
            )

            right.metric(
                "Days Remaining",
                get_days_remaining(course),
            )

            st.caption(
                f"Exam date: {format_date(course['exam_date'])}"
            )

            display_editable_mastery(course)

    # Display optional Canvas workload information
    if settings["canvas_enabled"]:

        st.subheader("Assignment Workload")

        workload = assignment_service.get_workload()

        columns = st.columns(3)

        columns[0].metric(
            "Pending Assignments",
            workload["assignment_count"],
        )

        columns[1].metric(
            "Known Workload",
            f"{workload['total_hours']:.1f}h",
        )

        columns[2].metric(
            "Missing Estimates",
            len(workload["unestimated_assignments"]),
        )

    else:

        st.info(
            "Canvas Sync is disabled. "
            "The core study planner is available."
        )


# ---------------------------------------------------------
# Courses and Exams
# ---------------------------------------------------------


def courses_page():

    page_heading(
        "Courses & Exams",
        "Manage courses, exam dates, and concept mastery.",
    )

    courses = get_courses()

    options = ["Add new course"] + [
        course["course_code"]
        for course in courses
    ]

    selection = st.selectbox(
        "Select a course to manage",
        options,
    )

    existing = next(
        (
            course for course in courses
            if course["course_code"] == selection
        ),
        None,
    )

    if existing:

        st.subheader("Edit Course")

        defaults = existing

    else:

        st.subheader("Create Course")

        defaults = {
            "course_code": "",
            "course_name": "",
            "exam_name": "Final Exam",
            "exam_date": (
                TODAY + timedelta(days=7)
            ).isoformat(),
            "concepts": [
                {
                    "name": "",
                    "difficulty": "Easy",
                    "mastery": 50,
                }
                for _ in range(3)
            ],
        }

    with st.form(f"course_form_{selection}"):

        left, right = st.columns(2)

        course_code = left.text_input(
            "Course Code",
            value=defaults["course_code"],
            disabled=existing is not None,
            placeholder="COSC 111",
        )

        course_name = right.text_input(
            "Course Name",
            value=defaults["course_name"],
            placeholder="Introduction to Programming",
        )

        exam_name = left.text_input(
            "Exam Name",
            value=defaults["exam_name"],
        )

        exam_date = right.date_input(
            "Exam Date",
            value=date.fromisoformat(
                defaults["exam_date"]
            ),
        )

        st.subheader("Exam Concepts")

        st.caption(
            "The current Bayesian model supports "
            "exactly three concepts per exam."
        )

        concepts = []

        for index, default in enumerate(
            defaults["concepts"]
        ):

            st.markdown(
                f"**Concept {index + 1}**"
            )

            name_column, difficulty_column = (
                st.columns([2, 1])
            )

            name = name_column.text_input(
                "Concept Name",
                value=default["name"],
                key=f"{selection}_name_{index}",
            )

            difficulty = difficulty_column.selectbox(
                "Difficulty",
                ["Easy", "Hard"],
                index=(
                    0 if default["difficulty"] == "Easy"
                    else 1
                ),
                key=f"{selection}_difficulty_{index}",
            )

            mastery = st.slider(
                "Current Mastery (%)",
                min_value=0,
                max_value=100,
                value=int(round(default["mastery"])),  # noqa: RUF046
                key=f"{selection}_mastery_{index}",
            )

            concepts.append({
                "name": name.strip(),
                "difficulty": difficulty,
                "mastery": mastery,
            })

            st.divider()

        submitted = st.form_submit_button(
            "Save Course",
            type="primary",
        )

    if submitted:

        course_code = course_code.strip().upper()

        if not course_code or not course_name.strip():

            st.error(
                "Course code and course name are required."
            )

            return

        if not exam_name.strip():

            st.error("An exam name is required.")

            return

        if any(
            not concept["name"]
            for concept in concepts
        ):

            st.error(
                "All three concepts must have names."
            )

            return

        if existing is None and any(
            course["course_code"] == course_code
            for course in courses
        ):

            st.error("This course already exists.")

            return

        course = {
            "course_code": course_code,
            "course_name": course_name.strip(),
            "exam_name": exam_name.strip(),
            "exam_date": exam_date.isoformat(),
            "concepts": concepts,
        }

        try:

            data_service.save_course(course)

            st.success("Course saved successfully.")

        except ValueError as error:

            st.error(str(error))


# ---------------------------------------------------------
# Single-Day Study Planner
# ---------------------------------------------------------


STRESS_LEVELS = ["Low", "Medium", "High"]


def current_planning_context(course, source):
    """Invalidate saved plans when the course, date or workload changes."""

    return (
        course,
        source,
        TODAY.isoformat(),
        settings["timezone"],
        settings["canvas_enabled"],
        settings["estimation_mode"],
        assignment_service.load_assignments()
        if settings["canvas_enabled"]
        else [],
    )


def single_day_planner(course):

    st.subheader("Today's Study Plan")

    source = select_availability_source(
        "daily_availability_source"
    )

    context = current_planning_context(course, source)
    if st.session_state.get("daily_context") != context:
        st.session_state.pop("daily_plan", None)
        st.session_state.pop("daily_inputs", None)

    inputs = st.session_state.get("daily_inputs", {})

    with st.form("daily_planner_form"):

        if source == "Google Calendar":

            left, right = st.columns(2)

            start_time = left.time_input(
                "Available From",
                value=inputs.get("start_time", time(8, 0)),
            )

            end_time = right.time_input(
                "Available Until",
                value=inputs.get("end_time", time(21, 0)),
            )

        else:

            available_hours = st.number_input(
                "Available hours today",
                min_value=0.0,
                max_value=24.0,
                value=inputs.get("available_hours", 8.0),
                step=0.5,
            )

        left, right = st.columns(2)

        stress = left.selectbox(
            "How stressed are you?",
            STRESS_LEVELS,
            index=STRESS_LEVELS.index(inputs.get("stress", "Medium")),
        )

        buffer_hours = right.number_input(
            "Time reserved for breaks (hours)",
            min_value=0.0,
            max_value=24.0,
            value=inputs.get("buffer_hours", 1.0),
            step=0.25,
        )

        submitted = st.form_submit_button(
            "Generate Study Plan",
            type="primary",
        )

    if submitted:
        st.session_state.pop("daily_plan", None)
        inputs = {"stress": stress, "buffer_hours": buffer_hours}

        try:
            if source == "Google Calendar":
                inputs.update(start_time=start_time, end_time=end_time)
                with st.spinner("Checking calendar availability..."):
                    availability = get_planning_availability(
                        source=source,
                        start_date=TODAY,
                        end_date=TODAY,
                        start_time=start_time,
                        end_time=end_time,
                    )
                available_minutes = availability[0]["total_available_minutes"]
            else:
                inputs["available_hours"] = available_hours
                available_minutes = round(available_hours * 60)

            plan = WorkloadAwarePlanner().generate_from_assignments(
                course_code=course["course_code"],
                concepts=course["concepts"],
                days_remaining=get_days_remaining(course),
                current_stress=stress,
                available_minutes=available_minutes,
                assignment_service=assignment_service,
                buffer_minutes=round(buffer_hours * 60),
                on_date=TODAY,
            )
        except (ValueError, RuntimeError) as error:
            st.error(str(error))
            return

        st.session_state["daily_context"] = context
        st.session_state["daily_inputs"] = inputs
        st.session_state["daily_plan"] = plan

    plan = st.session_state.get("daily_plan")
    if plan is None:
        return

    if source == "Google Calendar":
        available = format_duration(plan["time_budget"]["available_minutes"])
        st.caption(
            f"Google Calendar showed {available} available when this plan "
            "was generated. Generate it again to refresh availability."
        )

    st.subheader("Your Study Plan")

    budget = plan["time_budget"]

    recommendation = plan["analysis"]["recommended_action"]

    action = recommendation["action"]

    study_duration = format_duration(
        plan["total_minutes"]
    )

    # Generate a simple recommendation
    if action == "Intensive":

        headline = f"{study_duration} of focused study"

        description = (
            "Spend time strengthening your weaker concepts "
            "to prepare for your upcoming exam."
        )

    elif action == "Review":

        headline = f"{study_duration} of review"

        description = (
            "A shorter review is recommended based on "
            "your current mastery, stress, and available time."
        )

    else:

        headline = "No exam study recommended"

        description = (
            "No additional exam preparation is recommended "
            "within your current time budget."
        )

    if plan["constrained"]:

        description += (
            " Your study time has been adjusted to fit "
            "your available time."
        )

    # Display the main recommendation
    with st.container(border=True):

        st.caption("Today's recommendation")

        st.subheader(f":blue[{headline}]")

        st.write(description)

    for warning in plan["warnings"]:

        st.warning(warning)

    # Display the essential time information
    columns = st.columns(3)

    columns[0].metric(
        "Study Time",
        study_duration,
    )

    columns[1].metric(
        "Known Homework"
        if plan["unestimated_assignments"]
        else "Homework",
        format_duration(budget["homework_minutes"])
        if budget["homework_minutes"] > 0
        else (
            "Unknown"
            if plan["unestimated_assignments"]
            else "None"
        ),
    )

    columns[2].metric(
        "Free Time (Estimated)"
        if plan["unestimated_assignments"]
        else "Free Time After Breaks",
        format_duration(budget["unused_minutes"]),
    )

    # Display an ordered list of study activities
    if plan["study_blocks"]:

        st.subheader("What to Study")

        st.caption(
            "Work through these concepts in order."
        )

        for index, block in enumerate(
            plan["study_blocks"],
            start=1,
        ):

            with st.container(border=True):

                left, right = st.columns(
                    [4, 1],
                    vertical_alignment="center",
                )

                left.markdown(
                    f"**{index}. {block['concept']}**"
                )

                left.caption(
                    f"Current mastery: "
                    f"{block['mastery']:.0f}%"
                )

                right.markdown(
                    f"**:blue["
                    f"{format_duration(block['duration_minutes'])}"
                    f"]**"
                )

                st.progress(
                    block["duration_minutes"]
                    / plan["total_minutes"]
                )

                planned_focus_button(
                    course["course_code"], block, f"daily_focus_{index}"
                )

        st.markdown(
            f"**Total study time: {study_duration}**"
        )

    else:

        st.caption(
            "There are no exam study activities "
            "scheduled for today."
        )

    # Keep technical details available without
    # overwhelming the main study interface
    with st.expander("Why was this plan recommended?"):

        st.write(plan["explanation"])

        display_action_analysis(
            plan["analysis"]
        )


# ---------------------------------------------------------
# Multi-Day Study Planner
# ---------------------------------------------------------


def multi_day_planner(course):

    st.subheader("Your Exam Preparation Schedule")

    source = select_availability_source(
        "multi_day_availability_source"
    )

    exam_date = date.fromisoformat(
        course["exam_date"]
    )

    latest_date = exam_date - timedelta(days=1)

    planning_context = current_planning_context(course, source)
    if st.session_state.get("multi_day_context") != planning_context:
        st.session_state.pop("multi_day_inputs", None)
        st.session_state.pop("multi_day_schedule", None)
        st.session_state.pop("multi_day_publish_result", None)

    inputs = st.session_state.get("multi_day_inputs", {})

    with st.form("multi_day_planner_form"):

        left, right = st.columns(2)

        start_date = left.date_input(
            "Schedule Start Date",
            value=inputs.get("start_date", TODAY),
            min_value=TODAY,
            max_value=latest_date,
        )

        end_date = right.date_input(
            "Schedule End Date",
            value=inputs.get(
                "end_date", min(TODAY + timedelta(days=6), latest_date)
            ),
            min_value=TODAY,
            max_value=latest_date,
        )

        start_time = left.time_input(
            "Daily Start Time",
            value=inputs.get("start_time", time(9, 0)),
        )

        end_time = right.time_input(
            "Daily End Time",
            value=inputs.get("end_time", time(17, 0)),
        )

        stress = left.selectbox(
            "How stressed are you?",
            STRESS_LEVELS,
            index=STRESS_LEVELS.index(inputs.get("stress", "Medium")),
        )

        buffer_minutes = right.number_input(
            "Time reserved for breaks (minutes)",
            min_value=0,
            max_value=240,
            value=inputs.get("buffer_minutes", 60),
            step=15,
        )

        submitted = st.form_submit_button(
            "Generate Schedule",
            type="primary",
        )

    # Generate a new schedule when requested
    if submitted:

        # Remove the previous schedule and publishing result
        st.session_state.pop("multi_day_schedule", None)
        st.session_state.pop("multi_day_publish_result", None)

        st.session_state["schedule_revision"] = (
            st.session_state.get("schedule_revision", 0) + 1
        )

        if end_date < start_date:

            st.error(
                "Schedule end date must follow the start date."
            )

            return

        if end_time <= start_time:

            st.error(
                "Daily end time must follow the start time."
            )

            return

        try:

            with st.spinner(
                "Checking scheduling availability..."
            ):

                availability = get_planning_availability(
                    source=source,
                    start_date=start_date,
                    end_date=end_date,
                    start_time=start_time,
                    end_time=end_time,
                    lead_minutes=5,
                )

            scheduler = MultiDayScheduler(
                timezone_name=settings["timezone"]
            )

            schedule = scheduler.generate_schedule(
                course_code=course["course_code"],
                concepts=course["concepts"],
                exam_date=exam_date,
                current_stress=stress,
                availability=availability,
                assignment_service=assignment_service,
                daily_buffer_minutes=int(buffer_minutes),
            )

            validate_schedule(schedule)

            # Retain the generated schedule
            st.session_state["multi_day_schedule"] = schedule

            st.session_state["multi_day_context"] = planning_context
            st.session_state["multi_day_inputs"] = {
                "start_date": start_date,
                "end_date": end_date,
                "start_time": start_time,
                "end_time": end_time,
                "stress": stress,
                "buffer_minutes": buffer_minutes,
            }

        except (ValueError, RuntimeError) as error:

            st.error(str(error))

            return

    # Retrieve the most recently generated schedule
    schedule = st.session_state.get(
        "multi_day_schedule"
    )

    if schedule is None:
        return


    if schedule["ready_to_schedule"]:

        st.success(
            "Schedule generated successfully."
        )

    else:

        st.warning(
            "This schedule requires review before use."
        )

    for warning in schedule["warnings"]:

        st.warning(warning)

    columns = st.columns(4)

    columns[0].metric(
        "Planning Days",
        schedule["days_planned"],
    )

    columns[1].metric(
        "Exam Preparation",
        f"{schedule['total_study_minutes'] / 60:.2f}h",
    )

    columns[2].metric(
        "Homework",
        f"{schedule['total_homework_minutes'] / 60:.2f}h",
    )

    columns[3].metric(
        "Reserved Buffer",
        f"{schedule['total_buffer_minutes'] / 60:.2f}h",
    )

    # Display the daily workload using contrasting colours
    st.subheader("Your Daily Workload")

    dates = [
        format_date(day["date"])
        for day in schedule["daily_plans"]
    ]

    categories = [
        ("Exam Study", "study_minutes", "#3B82F6", "#FFFFFF"),
        ("Homework", "homework_minutes", "#F59E0B", "#111827"),
        ("Breaks", "buffer_minutes", "#A78BFA", "#111827"),
        ("Free Time", "unused_minutes", "#475569", "#FFFFFF"),
    ]

    figure = go.Figure()

    for label, field, color, text_color in categories:

        hours = [
            day[field] / 60
            for day in schedule["daily_plans"]
        ]

        labels = [
            f"{value:g}h" if value > 0 else ""
            for value in hours
        ]

        figure.add_trace(
            go.Bar(
                name=label,
                y=dates,
                x=hours,
                orientation="h",
                marker_color=color,
                text=labels,
                textposition="inside",
                insidetextanchor="middle",
                textfont=dict(  # noqa: C408
                    color=text_color,
                    size=15,
                ),
            )
        )

    figure.update_layout(
        barmode="stack",
        bargap=0.35,
        height=max(
            260,
            len(dates) * 65 + 120,
        ),
        margin=dict(  # noqa: C408
            l=10,
            r=15,
            t=45,
            b=40,
        ),
        legend=dict(  # noqa: C408
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
        ),
        uniformtext_minsize=12,
        uniformtext_mode="hide",
    )

    figure.update_xaxes(
        title="Hours",
        ticksuffix="h",
        rangemode="tozero",
        gridcolor="#253247",
        zeroline=False,
    )

    figure.update_yaxes(
        autorange="reversed",
        automargin=True,
        showgrid=False,
    )

    display_static_chart(figure)


    st.subheader("Generated Schedule")

    for day in schedule["daily_plans"]:

        with st.container(border=True):

            left, right = st.columns([3, 1])

            left.subheader(
                format_date(day["date"])
            )

            right.metric(
                "Recommended Action",
                day["recommended_action"],
            )

            with st.expander("Why this recommendation?"):

                st.write(day["explanation"])

            rows = []

            for event in day["events"]:

                start = datetime.fromisoformat(
                    event["start"]
                )

                end = datetime.fromisoformat(
                    event["end"]
                )

                rows.append({
                    "Start": start.strftime("%H:%M"),
                    "End": end.strftime("%H:%M"),
                    "Activity": event["title"],
                    "Type": event["event_type"],
                    "Minutes": event["duration_minutes"],
                })

            if rows:

                st.dataframe(
                    pd.DataFrame(rows),
                    hide_index=True,
                    width="stretch",
                )

                study_events = [
                    event for event in day["events"]
                    if event["event_type"] == "Study"
                ]
                if study_events:
                    event = st.selectbox(
                        "Study block",
                        study_events,
                        format_func=study_block_label,
                        key=f"focus_block_{day['date']}",
                    )
                    planned_focus_button(
                        course["course_code"], event, f"start_focus_{day['date']}"
                    )

            else:

                st.info(
                    "No activities scheduled for this day."
                )

    if schedule["unestimated_assignments"]:

        st.subheader("Assignments Missing Estimates")

        for title in schedule["unestimated_assignments"]:

            st.write(title)

    if schedule["unscheduled_assignments"]:

        st.subheader("Unscheduled Assignment Work")

        st.dataframe(
            pd.DataFrame(
                schedule["unscheduled_assignments"]
            ),
            hide_index=True,
            width="stretch",
        )

    display_schedule_publishing(schedule)

# Display the study planner
def study_planner_page():

    page_heading(
        "Study Planner",
        "Generate intelligent daily and multi-day study plans.",
    )

    course = select_course(
        key="planner_course",
        upcoming_only=True,
    )

    if course is None:
        return

    left, right = st.columns(2)

    left.metric(
        "Days Until Exam",
        get_days_remaining(course),
    )

    right.metric(
        "Overall Mastery",
        f"{get_average_mastery(course):.1f}%",
    )

    # Select the type of study plan
    mode = remembered_selectbox(
        "What would you like to plan?",
        [
            "Plan Today",
            "Plan Until Exam",
        ],
        key="planning_mode",
    )

    # Explain the selected planning mode
    if mode == "Plan Today":

        st.caption(
            "Find out what to study today and how much "
            "time to spend on each concept."
        )

    else:

        st.caption(
            "Create a personalized study schedule across "
            "multiple days leading up to your exam."
        )

    st.divider()

    # Display the selected planning interface
    if mode == "Plan Today":

        single_day_planner(course)

    else:

        multi_day_planner(course)


# ---------------------------------------------------------
# Bayesian Decision Analysis
# ---------------------------------------------------------


def decision_analysis_page():

    page_heading(
        "Decision Analysis",
        "Understand your options and find a balance "
        "between studying and wellbeing.",
    )

    course = select_course(
        key="analysis_course",
        upcoming_only=True,
    )

    if course is None:
        return

    left, right = st.columns(2)

    stress = left.selectbox(
        "How stressed are you?",
        ["Low", "Medium", "High"],
        index=1,
        key="analysis_stress",
    )

    right.markdown("**Upcoming Exam**")

    right.write(
        format_date(course["exam_date"])
    )

    # Define readable names for each study action
    action_names = {
        "Intensive": "Intensive Study",
        "Review": "Short Review",
        "Rest": "Rest",
    }

    # Define consistent probability colours
    success_color = "#34D399"
    stress_color = "#FBBF24"

    # Display a static probability bar
    def probability_bar(probability, color):

        percentage = max(
            0,
            min(100, probability * 100),
        )

        st.markdown(
            f"""
            <div aria-hidden="true" style="
                width: 100%;
                height: 9px;
                background-color: #263549;
                border-radius: 6px;
                overflow: hidden;
            ">
                <div style="
                    width: {percentage}%;
                    height: 100%;
                    background-color: {color};
                    border-radius: 6px;
                "></div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Reserve space for results above the priority controls
    results_container = st.container()

    # Initialize adjustable utility preferences
    if "analysis_pass_reward" not in st.session_state:

        st.session_state.analysis_pass_reward = 100

    if "analysis_stress_penalty" not in st.session_state:

        st.session_state.analysis_stress_penalty = 35

    # Restore the original utility preferences
    def reset_priorities():

        st.session_state.analysis_pass_reward = 100

        st.session_state.analysis_stress_penalty = 35

    # Allow students to experiment with their priorities
    with st.expander(
        "Experiment with Your Priorities",
        expanded=False,
    ):

        st.write(
            "Change how much importance Pathfinder places "
            "on passing your exam and avoiding high stress."
        )

        pass_reward = st.slider(
            "Exam Success Importance",
            min_value=10,
            max_value=200,
            step=5,
            key="analysis_pass_reward",
            help=(
                "Higher values place more importance "
                "on passing the exam."
            ),
        )

        stress_penalty = st.slider(
            "Stress Avoidance Importance",
            min_value=0,
            max_value=100,
            step=5,
            key="analysis_stress_penalty",
            help=(
                "Higher values favour actions with a "
                "lower probability of high stress."
            ),
        )

        st.button(
            "Reset Priorities",
            on_click=reset_priorities,
        )

        st.caption(
            "These preferences are for experimentation "
            "and do not change your saved study planner."
        )

    # Generate Bayesian evidence
    evidence = build_evidence(
        course["concepts"],
        get_days_remaining(course),
        stress,
    )

    # Evaluate the available study actions
    engine = StudyDecisionEngine(
        pass_reward=pass_reward,
        stress_penalty=stress_penalty,
    )

    analysis = engine.analyze_student(evidence)

    recommendation = analysis["recommended_action"]

    selected_action = recommendation["action"]

    selected_name = action_names[selected_action]

    readiness = analysis["readiness"]

    # Display the primary decision results
    with results_container:

        st.divider()

        with st.container(border=True):

            st.caption("YOUR RECOMMENDED DECISION")

            st.header(f":blue[{selected_name}]")

            if selected_action == "Intensive":

                description = (
                    "Additional exam preparation offers "
                    "the most benefit when considering "
                    "your current mastery and priorities."
                )

            elif selected_action == "Review":

                description = (
                    "A short review offers the best balance "
                    "between exam preparation and stress "
                    "with your current priorities."
                )

            else:

                description = (
                    "Taking time away from exam preparation "
                    "offers the highest expected benefit "
                    "with your current priorities."
                )

            st.write(description)

            columns = st.columns(3)

            columns[0].metric(
                "Study Time",
                format_duration(
                    recommendation["duration"] * 60
                ),
            )

            columns[1].metric(
                "Estimated Pass Chance",
                f"{recommendation['pass_probability']:.1%}",
            )

            columns[2].metric(
                "High Stress Risk",
                f"{recommendation['high_stress_probability']:.1%}",
            )

        # Display the student's readiness distribution
        st.subheader("How Prepared Are You?")

        st.caption(
            "Pathfinder estimates your exam readiness "
            "from your concept difficulty and mastery."
        )

        readiness_colors = {
            "Poor": "#F87171",
            "Moderate": "#FBBF24",
            "Good": "#34D399",
        }

        # Construct a static stacked probability bar
        segments = ""

        for state in ["Poor", "Moderate", "Good"]:

            percentage = readiness[state] * 100
            color = readiness_colors[state]

            segments += (
                f'<div style="width:{percentage}%;'
                f'height:22px;'
                f'background-color:{color};"></div>'
            )

        st.markdown(
            '<div style="display:flex;'
            'width:100%;'
            'height:22px;'
            'overflow:hidden;'
            'border-radius:6px;">'
            + segments +
            '</div>',
            unsafe_allow_html=True,
        )

        for column, state in zip(
            columns,
            ["Poor", "Moderate", "Good"],
        ):

            with column:

                st.markdown(
                    f"""
                    <span style="
                        color: {readiness_colors[state]};
                        font-weight: 500;
                    ">
                        {state}
                    </span>
                    """,
                    unsafe_allow_html=True,
                )

                st.subheader(
                    f"{readiness[state]:.1%}"
                )

        # Compare the possible study decisions
        st.subheader("Compare Your Options")

        st.caption(
            "See the potential benefits and stress risks "
            "associated with each study option."
        )

        for action in analysis["actions"]:

            is_recommended = (
                action["action"] == selected_action
            )

            with st.container(border=True):

                left, right = st.columns(
                    [3, 1],
                    vertical_alignment="center",
                )

                left.markdown(
                    f"**{action_names[action['action']]}**"
                )

                left.caption(
                    format_duration(
                        action["duration"] * 60
                    )
                )

                if is_recommended:

                    right.markdown(
                        ":blue[**Recommended**]"
                    )

                # Exam success probability
                left, right = st.columns([4, 1])

                left.write("Pass probability")

                right.markdown(
                    f"**:green["
                    f"{action['pass_probability']:.1%}"
                    f"]**"
                )

                probability_bar(
                    action["pass_probability"],
                    success_color,
                )

                # Predicted high stress probability
                left, right = st.columns([4, 1])

                left.write("High stress risk")

                right.markdown(
                    f"**:orange["
                    f"{action['high_stress_probability']:.1%}"
                    f"]**"
                )

                probability_bar(
                    action["high_stress_probability"],
                    stress_color,
                )

        st.caption(
            "These probabilities are estimates from "
            "Pathfinder's Bayesian model, not guarantees "
            "of actual exam performance."
        )

        # Display the student information when requested
        with st.expander("Your Current Concept Mastery"):

            display_mastery(course["concepts"])

            st.caption(
                "You can update your mastery directly "
                "from the Dashboard."
            )

    # Provide technical information for advanced users
    with st.expander("Explore the Bayesian Calculations"):

        st.subheader("Expected Utility")

        st.write(
            "Pathfinder compares the expected benefit "
            "of passing the exam against the risk "
            "of experiencing high stress."
        )

        st.latex(
            r"EU(a)=w_pP(\mathrm{Pass}\mid e,a)"
            r"-w_sP(\mathrm{High\ Stress}\mid e,a)"
        )

        left, right = st.columns(2)

        left.metric(
            "Exam Success Weight",
            pass_reward,
        )

        right.metric(
            "Stress Penalty Weight",
            stress_penalty,
        )

        # Construct a detailed comparison table
        rows = []

        for action in analysis["actions"]:

            success_utility = (
                pass_reward
                * action["pass_probability"]
            )

            stress_cost = (
                stress_penalty
                * action["high_stress_probability"]
            )

            rows.append({
                "Action": action_names[action["action"]],
                "Success Benefit": round(
                    success_utility, 2
                ),
                "Stress Cost": round(
                    stress_cost, 2
                ),
                "Expected Utility": round(
                    action["expected_utility"], 2
                ),
            })

        dataframe = pd.DataFrame(rows)

        st.dataframe(
            dataframe,
            hide_index=True,
            width="stretch",
        )

        # Display expected utility using a static chart
        figure = go.Figure()

        figure.add_trace(
            go.Bar(
                x=dataframe["Action"],
                y=dataframe["Expected Utility"],
                text=dataframe["Expected Utility"],
                texttemplate="%{text:.2f}",
                textposition="outside",
                cliponaxis=False,
                marker_color=[
                    "#3B82F6"
                    if name == selected_name
                    else "#475569"
                    for name in dataframe["Action"]
                ],
            )
        )

        figure.update_layout(
            height=320,
            margin=dict(  # noqa: C408
                l=20,
                r=20,
                t=35,
                b=30,
            ),
        )

        figure.update_xaxes(
            title=None,
            tickangle=0,
            showgrid=False,
        )

        figure.update_yaxes(
            title="Expected Utility",
            gridcolor="#253247",
            zeroline=True,
        )

        display_static_chart(figure)

        st.subheader("Bayesian Evidence")

        st.json(evidence)

        st.caption(
            "The model uses manually defined conditional "
            "probability tables and has not been calibrated "
            "against real student performance data."
        )


# ---------------------------------------------------------
# Simulation Lab
# ---------------------------------------------------------


def simulation_page():

    page_heading(
        "Simulation Lab",
        "Explore how Pathfinder adapts its study decisions "
        "to different students.",
    )

    action_names = {
        "Intensive": "Intensive Study",
        "Review": "Short Review",
        "Rest": "Rest",
    }

    # Select a fictional student profile
    profile_name = st.selectbox(
        "Student Profile",
        ["struggling", "average", "advanced"],
        format_func=lambda name: f"{name.capitalize()} Student",
        help=(
            "Each profile represents a fictional student "
            "with different mastery, stress, and exam urgency."
        ),
    )

    profile = get_profile(profile_name)

    # Display the student's starting condition
    with st.container(border=True):

        st.subheader(
            f"{profile_name.capitalize()} Student"
        )

        st.write(profile["description"])

        columns = st.columns(3)

        columns[0].metric(
            "Days Until Exam",
            profile["days_remaining"],
        )

        columns[1].metric(
            "Starting Mastery",
            f"{get_average_mastery(profile):.1f}%",
        )

        columns[2].metric(
            "Starting Stress",
            profile["current_stress"],
        )

        with st.expander("Starting Concept Mastery"):

            display_mastery(profile["concepts"])

    # Hide technical configuration by default
    with st.expander("Advanced Simulation Settings"):

        seed = st.number_input(
            "Random Seed",
            min_value=0,
            max_value=999999,
            value=42,
            step=1,
            key="simulation_seed",
            help=(
                "Using the same seed and student profile "
                "reproduces the same simulated outcomes."
            ),
        )

        st.caption(
            "Changing the seed may produce different "
            "future stress outcomes."
        )

    # Identify the current simulation configuration
    configuration = (
        profile_name,
        int(seed),
    )

    # Run and retain the simulation results
    if st.button(
        "Run Simulation",
        type="primary",
        icon=":material/play_arrow:",
    ):

        simulator = StudentSimulator(
            seed=int(seed)
        )

        result = simulator.simulate(profile)

        st.session_state["simulation_result"] = result

        st.session_state["simulation_configuration"] = (
            configuration
        )

    # Prevent displaying results from a different configuration
    if (
        st.session_state.get("simulation_configuration")
        != configuration
    ):

        return

    result = st.session_state.get("simulation_result")

    if result is None:
        return

    st.divider()

    st.header("Simulation Results")

    # -----------------------------------------------------
    # Overall Simulation Summary
    # -----------------------------------------------------

    with st.container(border=True):

        st.caption("OVERALL MASTERY IMPROVEMENT")

        st.header(
            f"{result['initial_mastery']:.1f}% "
            f"→ :blue[{result['final_mastery']:.1f}%]"
        )

        gain = result["total_mastery_gain"]

        st.markdown(
            f":green[**+{gain:.1f} percentage points**]"
            if gain >= 0
            else f"**{gain:.1f} percentage points**"
        )

        st.write(
            f"Over {result['days_simulated']} simulated days, "
            f"the student completed "
            f"{format_duration(result['total_study_minutes'])} "
            f"of exam preparation."
        )

        if result["final_stress"] == "High":

            st.caption(
                "The student finished the simulation with "
                "high stress, illustrating a potential "
                "trade-off between studying and wellbeing."
            )

        else:

            st.caption(
                "The student finished the simulation "
                "with low stress."
            )

    columns = st.columns(3)

    columns[0].metric(
        "Total Study Time",
        format_duration(result["total_study_minutes"]),
    )

    columns[1].metric(
        "Starting Stress",
        result["initial_stress"],
    )

    columns[2].metric(
        "Final Stress",
        result["final_stress"],
    )

    # -----------------------------------------------------
    # Mastery Progression
    # -----------------------------------------------------

    st.subheader("Mastery Progression")

    st.caption(
        "How the student's overall mastery changes "
        "throughout the simulation."
    )

    days = ["Start"]

    mastery_values = [result["initial_mastery"]]

    for index, day in enumerate(
        result["history"],
        start=1,
    ):

        days.append(f"Day {index}")

        mastery_values.append(day["mastery_after"])

    figure = go.Figure()

    figure.add_trace(
        go.Scatter(
            x=list(range(len(days))),
            y=mastery_values,
            mode="lines+markers+text",
            line=dict(  # noqa: C408
                color="#3B82F6",
                width=3,
            ),
            marker=dict(  # noqa: C408
                size=10,
                color="#60A5FA",
            ),
            text=[
                f"{value:.1f}%"
                for value in mastery_values
            ],
            textposition="top center",
            textfont=dict(  # noqa: C408
                color="#93C5FD",
                size=16,
            ),
            cliponaxis=False,
        )
    )

    figure.update_layout(
        height=320,
        showlegend=False,
        margin=dict(  # noqa: C408
            l=80,
            r=45,
            t=30,
            b=50,
        ),
    )

    figure.update_xaxes(
        tickmode="array",
        tickvals=list(range(len(days))),
        ticktext=days,
        range=[-0.25, len(days) - 0.75],
        tickangle=0,
        showgrid=False,
        zeroline=False,
        automargin=True,
        title=None,
    )

    figure.update_yaxes(
        range=[0, 110],
        tickvals=[0, 25, 50, 75, 100],
        ticksuffix="%",
        gridcolor="#263549",
        griddash="dot",
        zeroline=False,
        automargin=True,
        title=None,
    )

    display_static_chart(figure)


    # -----------------------------------------------------
    # Daily Simulation Timeline
    # -----------------------------------------------------

    st.subheader("How the Simulation Unfolded")

    st.caption(
        "Follow Pathfinder's decisions and the resulting "
        "changes in mastery and stress."
    )

    for index, day in enumerate(
        result["history"],
        start=1,
    ):

        action = day["action"]

        gain = (
            day["mastery_after"]
            - day["mastery_before"]
        )

        with st.container(border=True):

            left, right = st.columns(
                [3, 2],
                vertical_alignment="center",
            )

            left.subheader(f"Day {index}")

            left.caption(
                f"{day['days_remaining']} days until exam"
            )

            right.markdown(
                f"**:blue[{action_names[action]}]**"
            )

            right.caption(
                format_duration(day["duration_minutes"])
            )

            st.divider()

            # Display the change in mastery
            left, right = st.columns(
                [1, 2],
                vertical_alignment="center",
            )

            left.markdown("**Mastery**")

            right.markdown(
                f"{day['mastery_before']:.1f}% "
                f"→ {day['mastery_after']:.1f}% "
                f"· :green[+{gain:.1f} pp]"
            )

            # Display the change in stress
            left, right = st.columns(
                [1, 2],
                vertical_alignment="center",
            )

            left.markdown("**Stress**")

            if day["stress_after"] == "High":

                stress_after = ":orange[High]"

            else:

                stress_after = ":green[Low]"

            right.markdown(
                f"{day['stress_before']} "
                f"→ {stress_after}"
            )

            # Explain what the chosen action means
            if action == "Intensive":

                description = (
                    "Pathfinder selected a longer study "
                    "session to strengthen exam preparation."
                )

            elif action == "Review":

                description = (
                    "Pathfinder selected a shorter review "
                    "to balance preparation and stress."
                )

            else:

                description = (
                    "Pathfinder selected rest instead of "
                    "additional exam preparation."
                )

            st.caption(description)

            # Retain the technical reasoning for inspection
            with st.expander("View Decision Details"):

                columns = st.columns(3)

                columns[0].metric(
                    "Estimated Pass Chance",
                    f"{day['pass_probability']:.1%}",
                )

                columns[1].metric(
                    "High Stress Risk",
                    f"{day['high_stress_probability']:.1%}",
                )

                columns[2].metric(
                    "Expected Utility",
                    f"{day['expected_utility']:.2f}",
                )

                st.caption(
                    "These are model predictions at the "
                    "time the decision was made."
                )

    # -----------------------------------------------------
    # Concept Mastery Comparison
    # -----------------------------------------------------

    st.subheader("Concept Mastery Improvement")

    st.caption(
        "Compare the student's knowledge before "
        "and after the simulation."
    )

    initial_concepts = {
        concept["name"]: concept["mastery"]
        for concept in profile["concepts"]
    }

    concept_names = []

    before_values = []

    after_values = []

    for concept in result["final_concepts"]:

        concept_names.append(
            concept["name"]
        )

        before_values.append(
            initial_concepts[concept["name"]]
        )

        after_values.append(
            concept["mastery"]
        )

    figure = go.Figure()

    for label, values, color in [
        ("Before", before_values, "#475569"),
        ("After", after_values, "#3B82F6"),
    ]:
        figure.add_trace(
            go.Bar(
                name=label,
                y=concept_names,
                x=values,
                orientation="h",
                marker_color=color,
                text=[f"{value:.1f}%" for value in values],
                textposition="auto",
                cliponaxis=False,
            )
        )

    figure.update_layout(
        barmode="group",
        height=max(300, len(concept_names) * 85 + 100),
        bargap=0.3,
        margin=dict(l=20, r=40, t=45, b=40),  # noqa: C408
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0,
        },
    )

    figure.update_xaxes(
        range=[0, 110],
        tickvals=[0, 25, 50, 75, 100],
        ticksuffix="%",
        title="Mastery",
        gridcolor="#263549",
        zeroline=False,
    )

    figure.update_yaxes(
        autorange="reversed",
        automargin=True,
        showgrid=False,
    )

    display_static_chart(figure)


    # -----------------------------------------------------
    # Study Action Summary
    # -----------------------------------------------------

    st.subheader("Study Decisions Summary")

    columns = st.columns(3)

    for column, action in zip(
        columns,
        ["Intensive", "Review", "Rest"],
    ):

        count = result["action_counts"].get(
            action,
            0,
        )

        column.metric(
            action_names[action],
            f"{count} day" if count == 1
            else f"{count} days",
        )

    # -----------------------------------------------------
    # Technical Simulation Data
    # -----------------------------------------------------

    with st.expander("Detailed Simulation Data"):

        rows = []

        for index, day in enumerate(
            result["history"],
            start=1,
        ):

            rows.append({
                "Day": index,
                "Days Remaining": day["days_remaining"],
                "Action": day["action"],
                "Study Hours": day["duration_minutes"] / 60,
                "Mastery Before": round(
                    day["mastery_before"], 2
                ),
                "Mastery After": round(
                    day["mastery_after"], 2
                ),
                "Stress Before": day["stress_before"],
                "Stress After": day["stress_after"],
                "Pass Probability": round(
                    day["pass_probability"], 4
                ),
                "High Stress Probability": round(
                    day["high_stress_probability"], 4
                ),
                "Expected Utility": round(
                    day["expected_utility"], 2
                ),
            })

        st.dataframe(
            pd.DataFrame(rows),
            hide_index=True,
            width="stretch",
        )

        with st.expander("Inspect Raw Simulation Results"):

            st.json(result)

    st.divider()

    st.caption(
        "Simulation results are based on assumed learning "
        "rates, manually defined Bayesian probabilities, "
        "and sampled stress outcomes. They illustrate "
        "model behaviour rather than predict actual "
        "student performance."
    )


# ---------------------------------------------------------
# Focus Mode
# ---------------------------------------------------------


def study_block_label(event):
    """Distinguish scheduled blocks of the same concept by start time."""

    start = datetime.fromisoformat(event["start"])
    duration = format_duration(event["duration_minutes"])
    return f"{start:%H:%M} · {event['concept']} · {duration}"


def start_focus(timer):
    """Keep a single countdown across page changes in this Streamlit session."""

    timer.start()
    st.session_state["focus_timer"] = timer
    navigate_to("Focus Mode")


def planned_focus_button(course_code, block, key):
    """Start the selected block now without overwriting an unfinished timer."""

    current = st.session_state.get("focus_timer")
    if current is not None and current.status != "Complete":
        st.button(
            "Return to Focus Mode",
            key=key,
            on_click=navigate_to,
            args=("Focus Mode",),
        )
        return

    timer = FocusTimer(block["duration_minutes"], course_code, block["concept"])
    st.button(
        "Start Focus",
        key=key,
        icon=":material/timer:",
        on_click=start_focus,
        args=(timer,),
    )


def display_countdown(timer):
    """Render the clock and progress from the same sample of remaining time."""

    seconds = timer.remaining_seconds
    st.markdown(
        '<div style="text-align:center;font-size:clamp(3rem,10vw,6rem);'
        'font-weight:650;font-variant-numeric:tabular-nums;line-height:1.4">'
        f'{format_countdown(seconds)}</div>',
        unsafe_allow_html=True,
    )
    st.progress(1 - seconds / timer.total_seconds)


@st.fragment(run_every=1)
def running_countdown(timer):
    """Refresh just the clock while running and switch controls at zero."""

    if timer.remaining_seconds == 0:
        st.rerun()
    display_countdown(timer)


def sidebar_timer(timer):
    """Show a compact reminder without rerunning another page at completion."""

    label = "Break" if timer.is_break else "Focus"
    remaining = timer.remaining_seconds
    if remaining == 0:
        st.success(f"{label} complete.")
    else:
        st.caption(f"{label} · {timer.status}")
        st.markdown(f"**:blue[{format_countdown(remaining)}]**")
        st.progress(1 - remaining / timer.total_seconds)


live_sidebar_timer = st.fragment(run_every=1)(sidebar_timer)


def focus_setup():
    """Choose a study topic or take a timed break."""

    is_break = st.radio(
        "Session type", ["Study", "Break"], horizontal=True, key="focus_type"
    ) == "Break"

    code = None
    concept = None
    if not is_break:
        courses = {course["course_code"]: course for course in get_courses()}
        if courses:
            left, right = st.columns(2)
            code = left.selectbox(
                "Course",
                [*courses, None],
                format_func=lambda name: name or "General study",
                key="focus_course",
            )
            if code:
                concept = right.selectbox(
                    "Concept",
                    [item["name"] for item in courses[code]["concepts"]],
                    key=f"focus_concept_{code}",
                )

    presets = [5, 10, 15] if is_break else [25, 45, 60]
    duration = st.radio(
        "Duration",
        [*(f"{minutes} min" for minutes in presets), "Custom"],
        horizontal=True,
        key="break_duration" if is_break else "study_duration",
    )
    if duration == "Custom":
        minutes = st.number_input(
            "Duration in minutes",
            min_value=1,
            max_value=300,
            value=presets[0],
            key="custom_break" if is_break else "custom_study",
        )
    else:
        minutes = int(duration.split()[0])

    timer = FocusTimer(minutes, code, concept, is_break)
    display_countdown(timer)
    st.button(
        "Start Break" if is_break else "Start Focus",
        icon=":material/play_arrow:",
        key="focus_start",
        type="primary",
        width="stretch",
        on_click=start_focus,
        args=(timer,),
    )


def focus_mode_page():
    """Show the session controls without writing history or changing mastery."""

    page_heading(
        "Focus Mode",
        "Choose a study block or take a timed break.",
    )
    timer = st.session_state.get("focus_timer")
    with st.container(border=True):
        if timer is None:
            focus_setup()
        else:
            status = timer.status
            label = "Break" if timer.is_break else "General study"
            if timer.course_code:
                label = f"{timer.course_code} · {timer.concept}"
            st.subheader(label)
            st.caption(f"{status} · {format_duration(timer.duration_minutes)}")

            if status == "Running":
                running_countdown(timer)
            else:
                display_countdown(timer)

            if status == "Complete":
                st.success("Break complete." if timer.is_break else "Study block complete.")
                if not timer.is_break:
                    st.button(
                        "Take a 5-minute break",
                        icon=":material/coffee:",
                        type="primary",
                        width="stretch",
                        on_click=start_focus,
                        args=(FocusTimer(5, is_break=True),),
                    )
            else:
                running = status == "Running"
                st.button(
                    {"Ready": "Start", "Running": "Pause", "Paused": "Resume"}[status],
                    icon=":material/pause:" if running else ":material/play_arrow:",
                    key="focus_play_pause",
                    type="primary",
                    width="stretch",
                    on_click=timer.pause if running else timer.start,
                )

            reset, end = st.columns(2)
            reset.button(
                "Reset",
                icon=":material/restart_alt:",
                width="stretch",
                key="focus_reset",
                on_click=timer.reset,
                disabled=status == "Ready",
            )
            end.button(
                "New Timer" if status == "Complete" else "End Session",
                width="stretch",
                key="focus_end",
                on_click=st.session_state.pop,
                args=("focus_timer", None),
            )

    st.caption(
        "You can switch pages while the timer runs. Reloading the browser "
        "or closing this tab ends the timer."
    )


# ---------------------------------------------------------
# Assignment Management
# ---------------------------------------------------------


def clear_assignment_selection():
    """Discard checkbox selections when the visible assignment group changes."""

    for key in list(st.session_state):
        if key.startswith("bulk_assignment_"):
            del st.session_state[key]


def apply_assignment_status(selected, field, value):
    """Save the selected status before Streamlit refreshes the workload metrics."""

    try:
        changed = assignment_service.bulk_update_status(selected, field, value)
    except (ValueError, OSError):
        st.session_state["bulk_error"] = (
            "Could not update the selection. Refresh the list and try again."
        )
        return

    clear_assignment_selection()
    noun = "assignment" if changed == 1 else "assignments"
    count = f"{changed} {noun}"
    if field == "completed":
        status = "complete" if value else "incomplete"
        message = f"Marked {count} {status}."
    elif value:
        message = f"Excluded {count} from planning."
    else:
        message = f"Included {count} in planning."

    st.session_state["bulk_notice"] = message


def bulk_assignment_editor(assignments, filter_mode):
    """Select active assignments within one status and optional course filter."""

    course = st.selectbox(
        "Course",
        [None, *sorted({item["course"] for item in assignments})],
        format_func=lambda name: "All courses" if name is None else name,
        key="bulk_course",
        on_change=clear_assignment_selection,
    )

    visible = [
        item for item in assignments
        if course is None or item["course"] == course
    ]

    def select_all():
        """Select only the rows currently displayed."""

        for item in visible:
            st.session_state[f"bulk_assignment_{item['id']}"] = True

    with st.container(border=True):
        summary, select, clear = st.columns([3, 1, 1], vertical_alignment="center")
        select.button("Select All", on_click=select_all, width="stretch")
        clear.button("Clear", on_click=clear_assignment_selection, width="stretch")
        actions = st.container()
        st.divider()

        selected = []

        for item in visible:
            deadline = datetime.fromisoformat(item["due_datetime"]).astimezone(
                local_timezone
            )
            row, due = st.columns([3, 1], vertical_alignment="center")
            if row.checkbox(
                f"{item['course']} · {item['title']}",
                key=f"bulk_assignment_{item['id']}",
            ):
                selected.append(item["id"])

            due_text = f"Due {deadline:%b %d, %Y}"
            if not item["all_day"]:
                due_text += f" at {deadline:%I:%M %p}"
            if item["completed"] and item["excluded"]:
                due_text += " · Completed and excluded"
            due.caption(due_text)

        summary.markdown(f"**{len(selected)} of {len(visible)} selected**")

        if filter_mode == "Completed":
            options = [("Mark Incomplete", "completed", False)]
        elif filter_mode == "Excluded":
            options = [("Include in Planner", "excluded", False)]
        else:
            options = [
                ("Mark Complete", "completed", True),
                ("Exclude from Planner", "excluded", True),
            ]

        columns = actions.columns(len(options))
        for index, (label, field, value) in enumerate(options):
            columns[index].button(
                label,
                key=f"bulk_{field}_{value}",
                disabled=not selected,
                type="primary" if index == 0 else "secondary",
                width="stretch",
                on_click=apply_assignment_status,
                args=(selected, field, value),
            )


def assignments_page():

    page_heading(
        "Assignments",
        "Manage your upcoming deadlines and workload.",
    )

    # Require Canvas Sync to be enabled
    if not settings["canvas_enabled"]:

        st.info(
            "Enable Canvas Sync in Settings to import "
            "your assignments and automatically include "
            "homework in your study plans."
        )

        st.button(
            "Open Settings",
            type="primary",
            icon=":material/settings:",
            on_click=navigate_to,
            args=("Settings",),
        )

        return

    # Canvas synchronization controls
    left, right = st.columns(
        [3, 1],
        vertical_alignment="center",
    )

    left.markdown(":green[**Canvas Sync Enabled**]")

    if right.button(
        "Sync Canvas",
        icon=":material/refresh:",
        width="stretch",
        type="primary",
    ):

        try:

            with st.spinner("Importing assignments..."):

                result = assignment_service.sync_from_canvas()
                clear_assignment_selection()

            st.success(
                f"{result['imported']} new assignments imported. "
                f"{result['updated']} assignments refreshed."
            )

        except (ValueError, RuntimeError, OSError):

            st.error(
                "Unable to sync Canvas. "
                "Check your calendar feed in Settings."
            )

    # Retrieve assignment information
    assignments = assignment_service.load_assignments()

    mode = settings["estimation_mode"]

    workload = assignment_service.get_workload(mode=mode)

    columns = st.columns(3)

    columns[0].metric(
        "Outstanding Assignments",
        workload["assignment_count"],
    )

    columns[1].metric(
        "Known Remaining Work",
        format_duration(workload["total_minutes"]),
    )

    columns[2].metric(
        "Missing Estimates",
        len(workload["unestimated_assignments"]),
    )

    # Display the selected workload estimation method
    st.caption(
        f"Estimation mode: "
        f"{'AI-assisted' if mode == 'ai' else 'Manual'}"
    )

    if not assignments:

        st.info(
            "No assignments have been imported yet. "
            "Select Sync Canvas to get started."
        )

        return

    st.divider()

    # Filter the assignment collection
    filters, controls = st.columns([3, 1], vertical_alignment="bottom")
    filter_mode = filters.selectbox(
        "Show Assignments",
        [
            "Upcoming",
            "Overdue",
            "Completed",
            "Excluded",
        ],
        key="assignment_filter",
        on_change=clear_assignment_selection,
    )

    bulk_edit = controls.toggle(
        "Bulk Edit",
        key="bulk_edit",
        on_change=clear_assignment_selection,
    )

    if notice := st.session_state.pop("bulk_notice", None):
        st.success(notice)

    if error := st.session_state.pop("bulk_error", None):
        st.error(error)

    visible_assignments = []

    for assignment in assignments:

        if not assignment["active"]:
            continue

        deadline = datetime.fromisoformat(
            assignment["due_datetime"]
        ).astimezone(local_timezone)

        overdue = deadline < datetime.now(local_timezone)

        if filter_mode == "Completed":

            visible = assignment["completed"]

        elif filter_mode == "Excluded":

            visible = assignment["excluded"]

        else:

            pending = (
                not assignment["completed"]
                and not assignment["excluded"]
            )

            visible = pending and (
                overdue if filter_mode == "Overdue"
                else not overdue
            )

        if visible:

            visible_assignments.append(assignment)

    visible_assignments.sort(
        key=lambda assignment: datetime.fromisoformat(
            assignment["due_datetime"]
        ).timestamp()
    )

    if not visible_assignments:

        st.info(
            f"No {filter_mode.lower()} assignments."
        )

        return

    if bulk_edit:
        bulk_assignment_editor(visible_assignments, filter_mode)
        return

    # Display individual assignments
    for assignment in visible_assignments:

        assignment_id = assignment["id"]

        estimate = assignment_service.get_estimate(
            assignment,
            mode,
        )

        remaining = assignment_service.get_remaining_minutes(
            assignment,
            mode,
        )

        deadline = datetime.fromisoformat(
            assignment["due_datetime"]
        ).astimezone(local_timezone)

        with st.container(border=True):

            left, right = st.columns([3, 1])

            left.markdown(
                f":blue[**{assignment['course']}**]"
            )

            right.caption(assignment["category"])

            st.subheader(assignment["title"])

            st.caption(
                f"Due {format_date(deadline.date())}"
            )

            if not assignment["all_day"]:

                st.caption(
                    f"Deadline: "
                    f"{deadline:%I:%M %p}".lstrip("0")
                )

            if assignment["completed"]:

                st.success("Completed")

            elif assignment["excluded"]:

                st.caption("Excluded from study planning")

            elif remaining is None:

                st.warning("Workload estimate required")

            else:

                left, right = st.columns([3, 1])

                left.markdown("**Remaining Work**")

                right.markdown(
                    f"**:blue[{format_duration(remaining)}]**"
                )

                progress = (
                    min(
                        1.0,
                        assignment["worked_minutes"] / estimate,
                    )
                    if estimate else 0.0
                )

                st.progress(progress)

                st.caption(
                    f"{format_duration(assignment['worked_minutes'])} "
                    f"worked of {format_duration(estimate)} estimated"
                )

            # Manage assignment workload
            if not assignment["completed"]:

                with st.expander("Edit Workload"):

                    manual_minutes = assignment["manual_minutes"]

                    with st.form(
                        f"workload_form_{assignment_id}"
                    ):

                        manual_hours = st.number_input(
                            "Estimated Total Work (hours)",
                            min_value=0.0,
                            max_value=100.0,
                            value=(
                                manual_minutes / 60
                                if manual_minutes is not None
                                else None
                            ),
                            step=0.25,
                            placeholder="Enter estimated hours",
                            help=(
                                "Estimate the total time needed "
                                "to finish the assignment."
                            ),
                        )

                        additional_minutes = st.number_input(
                            "Additional Time Worked (minutes)",
                            min_value=0,
                            max_value=6000,
                            value=0,
                            step=15,
                        )

                        override = assignment["manual_override"]

                        if mode == "ai":

                            override = st.checkbox(
                                "Use my estimate instead of AI",
                                value=override,
                            )

                        submitted = st.form_submit_button(
                            "Save Workload",
                            type="primary",
                        )

                    if submitted:

                        try:

                            if override and manual_hours is None:

                                raise ValueError(
                                    "Enter a manual estimate first."
                                )

                            if manual_hours is not None:

                                assignment_service.set_manual_estimate(
                                    assignment_id,
                                    minutes=round(manual_hours * 60),
                                    override_ai=override,
                                )

                            if additional_minutes > 0:

                                assignment_service.record_work(
                                    assignment_id,
                                    additional_minutes,
                                )

                            st.toast(
                                "Workload saved",
                                icon=":material/check_circle:",
                            )

                            st.rerun()

                        except (ValueError, OSError) as error:

                            st.error(str(error))

                    # Display AI estimation information
                    if assignment["ai_minutes"] is not None:

                        st.caption(
                            "Automatic estimate: "
                            + format_duration(
                                assignment["ai_minutes"]
                            )
                        )

                        details = assignment.get(
                            "estimation_details",
                            {},
                        )

                        if details.get("reasoning"):

                            st.write(details["reasoning"])

            # Assignment description
            if assignment["description"]:

                with st.expander("Assignment Description"):

                    from services.workload_estimator import clean_text

                    st.write(
                        clean_text(assignment["description"])
                    )

            # Completion and exclusion controls
            left, right = st.columns(2)

            if assignment["completed"]:

                if left.button(
                    "Mark Incomplete",
                    key=f"incomplete_{assignment_id}",
                ):

                    assignment_service.mark_completed(
                        assignment_id,
                        False,
                    )

                    st.rerun()

            else:

                if left.button(
                    "Mark Complete",
                    key=f"complete_{assignment_id}",
                    icon=":material/check:",
                    type="primary",
                ):

                    assignment_service.mark_completed(
                        assignment_id,
                        True,
                    )

                    st.rerun()

            if assignment["excluded"]:

                if right.button(
                    "Include in Planner",
                    key=f"include_{assignment_id}",
                ):

                    assignment_service.set_excluded(
                        assignment_id,
                        False,
                    )

                    st.rerun()

            else:

                if right.button(
                    "Exclude from Planner",
                    key=f"exclude_{assignment_id}",
                ):

                    assignment_service.set_excluded(
                        assignment_id,
                        True,
                    )

                    st.rerun()


# ---------------------------------------------------------
# Application Settings
# ---------------------------------------------------------


def display_estimation_results(results, estimator, allow_external):
    """Show saved estimates and explain how to handle remaining assignments."""

    successful = sum(
        result["estimated_minutes"] is not None
        for result in results
    )
    remaining = len(results) - successful

    if successful:
        noun = "estimate" if successful == 1 else "estimates"
        st.success(f"{successful} workload {noun} generated.")

    if estimator.rate_limited:
        st.warning(
            "Gemini quota reached. Local duration hints were still "
            "processed. Try again later or enter durations manually."
        )
    elif estimator.provider_error:
        st.warning(
            f"{estimator.provider_error} Local duration hints were still processed."
        )
    elif remaining and not allow_external:
        action = (
            "Allow Gemini to analyze assignment content"
            if estimator.is_ai_available()
            else "Enter a Gemini API key and allow assignment analysis"
        )
        st.info(
            "No duration hints were found for the remaining assignments. "
            f"{action} to use AI estimates, or enter durations manually."
        )
    elif remaining:
        subject = (
            "1 assignment still needs"
            if remaining == 1
            else f"{remaining} assignments still need"
        )
        st.warning(f"{subject} a manual estimate.")

    rows = []

    for result in results:
        minutes = result["estimated_minutes"]
        rows.append({
            "Assignment": result["title"],
            "Estimated Workload": (
                format_duration(minutes)
                if minutes is not None
                else "Manual estimate required"
            ),
            "Source": result["source"],
            "Confidence": (
                result["confidence"] if minutes is not None else "N/A"
            ),
        })

    st.dataframe(
        pd.DataFrame(rows),
        hide_index=True,
        width="stretch",
    )


def settings_page():

    from zoneinfo import available_timezones

    from services.calendar_service import (
        CREDENTIALS_FILE,
        TOKEN_FILE,
        GoogleCalendarService,
    )
    from services.canvas_service import CanvasService
    from services.workload_estimator import WorkloadEstimator

    page_heading(
        "Settings",
        "Personalize Pathfinder and manage your integrations.",
    )

    saved_settings = settings_service.load_settings()

    revision = st.session_state.get(
        "settings_revision", 0
    )

    # Display confirmation after refreshing the page
    notice = st.session_state.pop(
        "settings_notice", None
    )

    if notice:

        st.success(notice)

    # Refresh the settings interface after saving
    def refresh_settings(message):

        st.session_state["settings_notice"] = message

        st.session_state["settings_revision"] = (
            revision + 1
        )

        st.rerun()

    # -----------------------------------------------------
    # Canvas Integration
    # -----------------------------------------------------

    with st.container(border=True):

        st.subheader(":material/school: Canvas Sync")

        st.caption(
            "Automatically import assignments and deadlines "
            "into your academic study plans."
        )

        canvas_enabled = st.toggle(
            "Enable Canvas Sync",
            value=saved_settings["canvas_enabled"],
            key=f"canvas_enabled_{revision}",
        )

        if canvas_enabled:

            st.divider()

            has_saved_feed = bool(
                saved_settings["canvas_feed_url"]
            )

            if has_saved_feed:

                st.markdown(
                    ":green[:material/check_circle: "
                    "Calendar feed saved]"
                )

            feed_url = st.text_input(
                "Canvas Calendar Feed URL",
                type="password",
                placeholder=(
                    "Leave blank to keep your saved feed"
                    if has_saved_feed
                    else "Paste your Canvas calendar feed"
                ),
                key=f"canvas_feed_{revision}",
            )

            with st.expander("Where do I find my calendar feed?"):

                st.markdown(
                    """
                    1. Sign in to Canvas.
                    2. Open **Calendar**.
                    3. Select **Calendar Feed**.
                    4. Copy the calendar subscription URL.
                    5. Paste it into the field above.
                    """
                )

                st.link_button(
                    "Open UBC Canvas",
                    "https://canvas.ubc.ca",
                    icon=":material/open_in_new:",
                )

                st.caption(
                    "Your calendar feed contains a private "
                    "access token. Do not share it."
                )

            st.subheader("Workload Estimation")

            estimation_mode = st.selectbox(
                "Estimation Method",
                ["manual", "ai"],
                index=(
                    0
                    if saved_settings["estimation_mode"]
                    == "manual"
                    else 1
                ),
                format_func=lambda mode: (
                    "Manual"
                    if mode == "manual"
                    else "AI-assisted"
                ),
                key=f"estimation_mode_{revision}",
            )

            if estimation_mode == "manual":

                st.caption(
                    "Enter your own estimated completion "
                    "times for each assignment."
                )

            else:

                st.caption(
                    "Automatically detect workload hints "
                    "and optionally use AI to estimate "
                    "assignment completion times."
                )

            if st.button(
                "Save & Sync Canvas",
                type="primary",
                icon=":material/sync:",
            ):

                selected_feed = (
                    feed_url.strip()
                    or saved_settings["canvas_feed_url"]
                )

                if not selected_feed:

                    st.error(
                        "Please enter your Canvas "
                        "calendar feed URL."
                    )

                else:

                    try:

                        with st.spinner(
                            "Connecting to Canvas..."
                        ):

                            # Verify the feed before saving it
                            canvas = CanvasService(
                                feed_url=selected_feed,
                                timezone=saved_settings[
                                    "timezone"
                                ],
                            )

                            events = canvas.get_events()

                            settings_service.update_settings(
                                canvas_enabled=True,
                                canvas_feed_url=selected_feed,
                                estimation_mode=estimation_mode,
                            )

                            result = (
                                assignment_service.sync_events(
                                    events
                                )
                            )

                        refresh_settings(
                            "Canvas synchronized successfully. "
                            f"{result['imported']} new "
                            "assignments imported and "
                            f"{result['updated']} refreshed."
                        )

                    except (
                        ValueError,
                        RuntimeError,
                        OSError,
                    ):

                        st.error(
                            "Unable to synchronize Canvas. "
                            "Check your calendar feed "
                            "and internet connection."
                        )

        else:

            st.caption(
                "Canvas Sync is optional. Pathfinder's "
                "core study planner remains available."
            )

            if saved_settings["canvas_enabled"] and st.button(
                "Save Changes",
                type="primary",
            ):

                settings_service.disable_canvas()

                refresh_settings(
                    "Canvas Sync disabled."
                )

        # Allow the saved calendar feed to be removed
        if saved_settings["canvas_feed_url"]:

            st.divider()

            if st.button(
                "Disconnect Canvas",
                icon=":material/link_off:",
            ):

                settings_service.disconnect_canvas()

                refresh_settings(
                    "Canvas disconnected. "
                    "Previously imported assignments "
                    "have been retained."
                )

    # -----------------------------------------------------
    # AI Workload Estimation
    # -----------------------------------------------------

    if (
        saved_settings["canvas_enabled"]
        and saved_settings["estimation_mode"] == "ai"
    ):

        with st.container(border=True):

            st.subheader(
                ":material/psychology: AI Workload Estimation"
            )

            st.caption(
                "Generate estimated completion times "
                "for outstanding assignments."
            )

            estimator = WorkloadEstimator()

            if estimator.is_ai_available():

                st.markdown(
                    ":green[:material/check_circle: "
                    "API key configured]"
                )

            else:

                # Streamlit removes widget state when the Settings page is hidden.
                key_field = "settings_gemini_api_key"
                if key_field not in st.session_state:
                    st.session_state[key_field] = st.session_state.get(
                        "gemini_session_key", ""
                    )

                def remember_gemini_key():
                    """Keep the masked input in this session and require fresh consent."""

                    value = st.session_state[key_field].strip()
                    if value:
                        st.session_state["gemini_session_key"] = value
                    else:
                        st.session_state.pop("gemini_session_key", None)
                    st.session_state[f"ai_consent_{revision}"] = False

                api_key = st.text_input(
                    "Google Gemini API Key (Optional)",
                    type="password",
                    placeholder="Enter an API key",
                    key=key_field,
                    on_change=remember_gemini_key,
                    help=(
                        "Pathfinder keeps this key in memory for this session "
                        "only. Clear the field to forget it."
                    ),
                )

                if api_key.strip():
                    estimator = WorkloadEstimator(api_key=api_key)
                else:
                    st.caption(
                        "Without an API key, Pathfinder can still extract "
                        "duration hints from assignment titles. "
                        "[Get a Gemini API key in Google AI Studio]"
                        "(https://aistudio.google.com/apikey)"
                    )

            allow_external = False

            if estimator.is_ai_available():

                allow_external = st.checkbox(
                    "Allow Google Gemini to analyze assignment content",
                    value=False,
                    key=f"ai_consent_{revision}",
                    help=(
                        "Pathfinder sends titles, categories and cleaned "
                        "descriptions for assignments without duration hints."
                    ),
                )

                st.caption(
                    "Google may use free-tier content to improve its "
                    "products, and people may review it. Only share "
                    "non-sensitive content you have permission to send. "
                    "Paid projects may incur charges."
                )

            st.divider()

            # Limit estimation to the next 30 days,
            # including outstanding overdue assignments
            estimation_end = (
                TODAY + timedelta(days=30)
            )

            def request_estimates():
                """Run estimation once before refreshing the assignment count."""

                st.session_state["request_estimates"] = True

            results = None

            if st.session_state.pop("request_estimates", False):

                try:
                    with st.spinner("Estimating assignment workloads..."):
                        results = estimator.estimate_pending(
                            assignment_service,
                            allow_external=allow_external,
                            end_date=estimation_end,
                        )

                except Exception:  # noqa: BLE001
                    st.error(
                        "Automatic estimation could not be completed. "
                        "Your existing estimates have been retained."
                    )

            pending = (
                assignment_service.get_pending_assignments(
                    end_date=estimation_end,
                )
            )

            eligible = [
                assignment
                for assignment in pending
                if (
                    not assignment["manual_override"]
                    and assignment["ai_minutes"] is None
                )
            ]

            st.metric(
                "Assignments Without Automatic Estimates",
                len(eligible),
            )

            st.caption(
                "Existing estimates and manual overrides "
                "will not be overwritten. This includes "
                "unfinished overdue assignments."
            )

            st.button(
                "Generate Workload Estimates",
                key="generate_workload_estimates",
                type="primary",
                icon=":material/auto_awesome:",
                disabled=not eligible,
                on_click=request_estimates,
            )

            if results:
                display_estimation_results(
                    results,
                    estimator,
                    allow_external,
                )

            st.button(
                "View Assignments",
                icon=":material/assignment:",
                on_click=navigate_to,
                args=("Assignments",),
            )

    # -----------------------------------------------------
    # Google Calendar Integration
    # -----------------------------------------------------

    with st.container(border=True):

        st.subheader(
            ":material/calendar_month: Google Calendar"
        )

        st.caption(
            "Use your calendar availability to plan "
            "around existing commitments."
        )

        connected_calendar = st.session_state.get(
            "google_calendar_service"
        )

        if connected_calendar is not None:

            st.markdown(
                ":green[:material/check_circle: "
                "Google Calendar connected]"
            )

        elif TOKEN_FILE.exists():

            st.caption(
                "Saved authorization available. "
                "Connect to restore your calendar session."
            )

        else:

            st.caption("Google Calendar is not connected.")

        if not CREDENTIALS_FILE.exists() and not TOKEN_FILE.exists():

            st.info(
                "Google Calendar requires a local "
                "Google OAuth credentials file."
            )

            with st.expander("Google Calendar Setup"):

                st.markdown(
                    """
                    1. Create a project in Google Cloud.
                    2. Enable the Google Calendar API.
                    3. Create a Desktop OAuth client.
                    4. Download the credentials file.
                    5. Rename it to `credentials.json`.
                    6. Place it in the Pathfinder directory.
                    """
                )

                st.link_button(
                    "Open Google Cloud Console",
                    "https://console.cloud.google.com/",
                )

        if connected_calendar is None:

            if st.button(
                "Connect Google Calendar",
                type="primary",
                icon=":material/link:",
                disabled=(
                    not CREDENTIALS_FILE.exists()
                    and not TOKEN_FILE.exists()
                ),
            ):

                try:

                    with st.spinner(
                        "Connecting to Google Calendar..."
                    ):

                        calendar = GoogleCalendarService()

                        calendar.connect()

                        calendars = calendar.list_calendars()

                    st.session_state[
                        "google_calendar_service"
                    ] = calendar

                    refresh_settings(
                        "Google Calendar connected. "
                        f"{len(calendars)} accessible "
                        "calendars found."
                    )

                except Exception:  # noqa: BLE001

                    st.error(
                        "Unable to connect Google Calendar. "
                        "Check your credentials and OAuth setup."
                    )

        else:

            if st.button(
                "Check Calendar Availability",
                icon=":material/calendar_today:",
            ):

                try:

                    tomorrow = TODAY + timedelta(days=1)

                    availability = (
                        connected_calendar.get_daily_availability(
                            planning_date=tomorrow,
                            timezone_name=saved_settings[
                                "timezone"
                            ],
                            calendar_ids=["primary"],
                        )
                    )

                    st.markdown(
                        f"**{format_date(tomorrow)}**"
                    )

                    st.metric(
                        "Available Time",
                        format_duration(
                            availability[
                                "total_available_minutes"
                            ]
                        ),
                    )

                    rows = []

                    for start, end in availability[
                        "free_periods"
                    ]:

                        rows.append({
                            "Start": start.strftime("%H:%M"),
                            "End": end.strftime("%H:%M"),
                        })

                    if rows:

                        st.dataframe(
                            pd.DataFrame(rows),
                            hide_index=True,
                            width="stretch",
                        )

                    else:

                        st.info(
                            "No available time slots."
                        )

                except Exception:  # noqa: BLE001

                    st.error(
                        "Unable to retrieve calendar "
                        "availability."
                    )

        if (
            connected_calendar is not None
            or TOKEN_FILE.exists()
        ) and st.button(
            "Disconnect Google Calendar",
            icon=":material/link_off:",
        ):

            try:

                TOKEN_FILE.unlink(missing_ok=True)

                st.session_state.pop(
                    "google_calendar_service",
                    None,
                )

                refresh_settings(
                    "Google Calendar disconnected locally."
                )

            except OSError:

                st.error(
                    "Unable to remove the saved "
                    "calendar authorization."
                )

        st.caption(
            "Pathfinder reads calendar availability and "
            "publishes approved schedules to its own "
            "dedicated calendar. Existing personal "
            "calendar events are not modified. "
            "Disconnecting removes local authorization "
            "but retains previously published events."
        )

    # -----------------------------------------------------
    # General Preferences
    # -----------------------------------------------------

    with st.container(border=True):

        st.subheader(
            ":material/language: General Preferences"
        )

        timezones = sorted(
            available_timezones()
        )

        current_timezone = saved_settings["timezone"]

        if current_timezone not in timezones:

            timezones.append(current_timezone)

            timezones.sort()

        timezone_name = st.selectbox(
            "Timezone",
            timezones,
            index=timezones.index(current_timezone),
            key=f"timezone_{revision}",
        )

        if st.button("Save Preferences"):

            try:

                settings_service.set_timezone(
                    timezone_name
                )

                refresh_settings(
                    "Preferences saved successfully."
                )

            except (ValueError, OSError):

                st.error(
                    "Unable to save preferences."
                )

    # -----------------------------------------------------
    # Application Information
    # -----------------------------------------------------

    with st.container(border=True):

        st.subheader("About Pathfinder")

        st.markdown("**Pathfinder v0.1.0**")

        st.write(
            "An intelligent academic planning application "
            "using Bayesian inference, expected utility, "
            "workload estimation, and automated scheduling."
        )

        st.caption("COSC 329 Course Project")

        st.link_button(
            "View GitHub Repository",
            "https://github.com/Timnims/bayesian-study-planner",
            icon=":material/code:",
        )


# ---------------------------------------------------------
# Application Navigation
# ---------------------------------------------------------


# Initialize the selected navigation page
if "active_page" not in st.session_state:

    st.session_state.active_page = "Dashboard"


# Define navigation tabs and icons
navigation = {
    "Dashboard": ":material/dashboard:",
    "Courses & Exams": ":material/school:",
    "Study Planner": ":material/calendar_month:",
    "Focus Mode": ":material/timer:",
    "Decision Analysis": ":material/psychology:",
    "Simulation Lab": ":material/science:",
    "Assignments": ":material/assignment:",
    "Settings": ":material/settings:",
}


# Update the selected page
def navigate_to(page_name):

    st.session_state.active_page = page_name


# Render the application sidebar
with st.sidebar:

    st.title("🧭 Pathfinder")

    st.caption("Intelligent Academic Planning")

    active_timer = st.session_state.get("focus_timer")
    if active_timer is not None and st.session_state.active_page != "Focus Mode":
        if active_timer.status == "Running":
            live_sidebar_timer(active_timer)
        else:
            sidebar_timer(active_timer)

    st.divider()

    st.caption("WORKSPACE")

    # Display vertical navigation tabs
    for page_name, icon in navigation.items():

        selected = (
            st.session_state.active_page == page_name
        )

        st.button(
            page_name,
            icon=icon,
            key=f"nav_{page_name}",
            width="stretch",
            type="primary" if selected else "tertiary",
            on_click=navigate_to,
            args=(page_name,),
        )

    st.divider()

    st.caption("INTEGRATIONS")

    if settings["canvas_enabled"]:

        st.success("Canvas Sync Enabled")

    else:

        st.caption("Canvas Sync Disabled")

    st.caption(
        f"Estimation: {settings['estimation_mode']}"
    )

    st.divider()

    st.caption("COSC 329 Course Project")

    st.caption("Pathfinder v0.1.0")


# Retrieve the selected page
page = st.session_state.active_page


# Route the selected application page
PAGES = {
    "Dashboard": dashboard_page,
    "Courses & Exams": courses_page,
    "Study Planner": study_planner_page,
    "Focus Mode": focus_mode_page,
    "Decision Analysis": decision_analysis_page,
    "Simulation Lab": simulation_page,
    "Assignments": assignments_page,
    "Settings": settings_page,
}


# Render the selected page
PAGES[page]()
