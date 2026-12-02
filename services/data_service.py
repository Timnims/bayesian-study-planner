"""
Pathfinder - Data Service

Manages persistent course information, concept mastery,
exam dates, and completed study session history.
"""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

# Locate the data directory relative to the project root
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


# Validate a numerical mastery value
def validate_mastery(mastery):

    if not isinstance(mastery, (int, float)):
        raise ValueError("Mastery must be numerical")  # noqa: TRY004

    if not 0 <= mastery <= 100:
        raise ValueError("Mastery must be between 0 and 100")


class DataService:
    """
    Provides methods for loading, saving, updating,
    and deleting persistent student information.
    """

    # Initialize storage paths
    def __init__(self, data_dir=DATA_DIR):

        self.data_dir = Path(data_dir)

        self.data_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.courses_file = self.data_dir / "courses.json"
        self.history_file = self.data_dir / "study_history.json"

    # Read information from a JSON file
    def load_json(self, file_path):

        if not file_path.exists():
            return []

        content = file_path.read_text(encoding="utf-8")

        if not content.strip():
            return []

        try:

            data = json.loads(content)

        except json.JSONDecodeError as error:

            raise ValueError(
                f"Invalid JSON file: {file_path.name}"
            ) from error

        if not isinstance(data, list):

            raise ValueError(  # noqa: TRY004
                f"{file_path.name} must contain a JSON list"
            )

        return data

    # Save JSON data using atomic file replacement
    def save_json(self, file_path, data):

        temporary_path = None

        try:

            with NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=file_path.parent,
                delete=False,
            ) as temporary_file:

                temporary_path = Path(temporary_file.name)

                json.dump(
                    data,
                    temporary_file,
                    indent=4,
                    allow_nan=False,
                )

            temporary_path.replace(file_path)

        finally:

            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    # Load all saved courses
    def load_courses(self):

        return self.load_json(self.courses_file)

    # Find a specific course using its course code
    def get_course(self, course_code):

        courses = self.load_courses()

        for course in courses:

            if course["course_code"] == course_code:
                return course

        return None

    # Validate course information before saving
    def validate_course(self, course):

        required_fields = [
            "course_code",
            "course_name",
            "exam_name",
            "exam_date",
            "concepts",
        ]

        for field in required_fields:

            if field not in course:
                raise ValueError(f"Missing course field: {field}")

        for field in required_fields[:4]:

            if not isinstance(course[field], str):
                raise ValueError(f"{field} must be a string")  # noqa: TRY004

            if not course[field].strip():
                raise ValueError(f"{field} cannot be empty")

        # Validate the exam date
        try:

            date.fromisoformat(course["exam_date"])

        except ValueError as error:

            raise ValueError("Invalid exam date") from error

        concepts = course["concepts"]

        if not isinstance(concepts, list) or len(concepts) != 3:
            raise ValueError("Exactly three concepts are required")

        names = []

        for concept in concepts:

            for field in ["name", "difficulty", "mastery"]:

                if field not in concept:

                    raise ValueError(
                        f"Missing concept field: {field}"
                    )

            if not isinstance(concept["name"], str):
                raise ValueError("Concept name must be a string")  # noqa: TRY004

            if not concept["name"].strip():
                raise ValueError("Concept name cannot be empty")

            if concept["difficulty"] not in ["Easy", "Hard"]:
                raise ValueError("Invalid concept difficulty")

            validate_mastery(concept["mastery"])

            names.append(concept["name"])

        if len(names) != len(set(names)):
            raise ValueError("Concept names must be unique")

    # Create a new course or update an existing course
    def save_course(self, course):

        self.validate_course(course)

        courses = self.load_courses()

        for index, existing_course in enumerate(courses):

            if existing_course["course_code"] == course["course_code"]:

                courses[index] = course

                self.save_json(self.courses_file, courses)

                return

        courses.append(course)

        self.save_json(self.courses_file, courses)

    # Delete a course without deleting its study history
    def delete_course(self, course_code):

        courses = self.load_courses()

        updated_courses = [
            course for course in courses
            if course["course_code"] != course_code
        ]

        if len(updated_courses) == len(courses):
            raise ValueError(f"Course not found: {course_code}")

        self.save_json(self.courses_file, updated_courses)

    # Update mastery for an individual concept
    def update_mastery(self, course_code, concept_name, mastery):

        validate_mastery(mastery)

        course = self.get_course(course_code)

        if course is None:
            raise ValueError(f"Course not found: {course_code}")

        for concept in course["concepts"]:

            if concept["name"] == concept_name:

                concept["mastery"] = mastery

                self.save_course(course)

                return

        raise ValueError(f"Concept not found: {concept_name}")

    # Load all completed study sessions
    def load_history(self):

        return self.load_json(self.history_file)

    # Retrieve study history for a specific course
    def get_course_history(self, course_code):

        return [
            session for session in self.load_history()
            if session["course_code"] == course_code
        ]

    # Record a completed study session
    def record_session(
        self,
        course_code,
        concept_name,
        duration_minutes,
        mastery_before,
        mastery_after,
    ):

        validate_mastery(mastery_before)
        validate_mastery(mastery_after)

        if not isinstance(duration_minutes, int):
            raise ValueError("Duration must be an integer")  # noqa: TRY004

        if duration_minutes <= 0:
            raise ValueError("Study duration must be positive")

        course = self.get_course(course_code)

        if course is None:
            raise ValueError(f"Course not found: {course_code}")

        if not any(
            concept["name"] == concept_name
            for concept in course["concepts"]
        ):
            raise ValueError(f"Concept not found: {concept_name}")

        session = {
            "timestamp": datetime.now(UTC).isoformat(),
            "course_code": course_code,
            "concept": concept_name,
            "duration_minutes": duration_minutes,
            "mastery_before": mastery_before,
            "mastery_after": mastery_after,
            "mastery_change": mastery_after - mastery_before,
        }

        history = self.load_history()

        history.append(session)

        self.save_json(self.history_file, history)

        return session

    def initialize_demo_data(self):
        """
        Initialize fictional course data for new users
        without overwriting existing course information.
        """

        if not self.load_courses():

            demo_course = {
                "course_code": "COSC 111",
                "course_name": "Introduction to Programming",
                "exam_name": "Final Exam",
                "exam_date": (
                    date.today() + timedelta(days=4)
                ).isoformat(),
                "concepts": [
                    {
                        "name": "Variables and Data Types",
                        "difficulty": "Easy",
                        "mastery": 80,
                    },
                    {
                        "name": "Conditionals and Loops",
                        "difficulty": "Hard",
                        "mastery": 60,
                    },
                    {
                        "name": "Functions and Methods",
                        "difficulty": "Hard",
                        "mastery": 50,
                    },
                ],
            }

            self.save_course(demo_course)

        # Initialize an empty history file if necessary
        history = self.load_history()

        if not history:
            self.save_json(self.history_file, [])
