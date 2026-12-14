# Pathfinder - Data Service Tests

from copy import deepcopy

import pytest

from services.data_service import DataService


# Create an isolated temporary data directory
@pytest.fixture
def service(tmp_path):

    return DataService(data_dir=tmp_path)


# Create a fictional course
@pytest.fixture
def course():

    return {
        "course_code": "COSC 111",
        "course_name": "Introduction to Programming",
        "exam_name": "Final Exam",
        "exam_date": "2026-12-07",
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


# Test loading courses from an empty directory
def test_empty_courses(service):

    assert service.load_courses() == []


# Test loading an empty study history
def test_empty_history(service):

    assert service.load_history() == []


# Test saving a new course
def test_save_course(service, course):

    service.save_course(course)

    courses = service.load_courses()

    assert len(courses) == 1

    assert courses[0] == course


# Test retrieving a specific course
def test_get_course(service, course):

    service.save_course(course)

    result = service.get_course("COSC 111")

    assert result == course


# Test updating an existing course
def test_update_course(service, course):

    service.save_course(course)

    course["exam_date"] = "2026-12-09"

    service.save_course(course)

    courses = service.load_courses()

    assert len(courses) == 1

    assert courses[0]["exam_date"] == "2026-12-09"


# Test saving multiple courses
def test_multiple_courses(service, course):

    service.save_course(course)

    second_course = deepcopy(course)

    second_course["course_code"] = "COSC 121"

    second_course["course_name"] = "Computer Science II"

    service.save_course(second_course)

    assert len(service.load_courses()) == 2


# Test deleting a course
def test_delete_course(service, course):

    service.save_course(course)

    service.delete_course("COSC 111")

    assert service.load_courses() == []


# Test that data persists between service instances
def test_course_persistence(service, course, tmp_path):

    service.save_course(course)

    new_service = DataService(
        data_dir=tmp_path
    )

    assert new_service.get_course("COSC 111") == course


# Test rejection of an invalid exam date
def test_invalid_exam_date(service, course):

    course["exam_date"] = "invalid-date"

    with pytest.raises(ValueError):

        service.save_course(course)


# Test rejection of missing course information
def test_missing_course_information(service, course):

    del course["course_code"]

    with pytest.raises(ValueError):

        service.save_course(course)


# Test rejection of invalid mastery values
@pytest.mark.parametrize(
    "mastery",
    [-10, 110],
)
def test_invalid_mastery(service, course, mastery):

    course["concepts"][0]["mastery"] = mastery

    with pytest.raises(ValueError):

        service.save_course(course)


# Test updating a concept's mastery
def test_update_mastery(service, course):

    service.save_course(course)

    service.update_mastery(
        "COSC 111",
        "Functions and Methods",
        75,
    )

    updated_course = service.get_course("COSC 111")

    assert updated_course["concepts"][2]["mastery"] == 75

    assert updated_course["concepts"][0]["mastery"] == 80


# Test recording a study session
def test_record_session(service, course):

    service.save_course(course)

    service.record_session(
        course_code="COSC 111",
        concept_name="Functions and Methods",
        duration_minutes=60,
        mastery_before=50,
        mastery_after=65,
    )

    history = service.load_history()

    assert len(history) == 1

    session = history[0]

    assert session["course_code"] == "COSC 111"

    assert session["duration_minutes"] == 60

    assert session["mastery_before"] == 50

    assert session["mastery_after"] == 65

    assert session["mastery_change"] == 15


# Test filtering study history by course
def test_course_history(service, course):

    service.save_course(course)

    second_course = deepcopy(course)

    second_course["course_code"] = "COSC 121"

    service.save_course(second_course)

    for course_code in ["COSC 111", "COSC 121"]:

        service.record_session(
            course_code=course_code,
            concept_name="Functions and Methods",
            duration_minutes=30,
            mastery_before=50,
            mastery_after=55,
        )

    history = service.get_course_history("COSC 111")

    assert len(history) == 1

    assert history[0]["course_code"] == "COSC 111"


# Test retaining study history after deleting a course
def test_preserve_study_history(service, course):

    service.save_course(course)

    service.record_session(
        course_code="COSC 111",
        concept_name="Functions and Methods",
        duration_minutes=30,
        mastery_before=50,
        mastery_after=55,
    )

    service.delete_course("COSC 111")

    assert service.load_courses() == []

    assert len(service.load_history()) == 1


# Test initialization of demonstration data
def test_initialize_demo_data(service):

    service.initialize_demo_data()

    courses = service.load_courses()

    assert len(courses) >= 1

    assert service.get_course("COSC 111") is not None


# Test that demo initialization does not overwrite user data
def test_preserve_existing_data(service, course):

    service.save_course(course)

    service.initialize_demo_data()

    assert service.load_courses() == [course]
