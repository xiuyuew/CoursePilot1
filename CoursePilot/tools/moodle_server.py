#moodle_server.py
import json
from pathlib import Path


DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "moodle_data.json"


def load_moodle_data(file_path=DATA_PATH):
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)


def find_course(course_name, data=None):
    if data is None:
        data = load_moodle_data()

    query = course_name.strip().lower()

    for course in data.get("courses", []):
        code = course.get("course_code", "").strip().lower()
        name = course.get("course_name", "").strip().lower()

        if query == code or query == name:
            return course

    for course in data.get("courses", []):
        code = course.get("course_code", "").strip().lower()
        name = course.get("course_name", "").strip().lower()

        if query in code or query in name:
            return course

    return None


def get_assignments(course_name):
    data = load_moodle_data()
    course = find_course(course_name, data)

    if not course:
        return {
            "found": False,
            "message": f"Course '{course_name}' not found."
        }

    return {
        "found": True,
        "course_code": course["course_code"],
        "course_name": course["course_name"],
        "assignments": course.get("assignments", [])
    }


def get_feedback(course_name, assignment_name=None):
    data = load_moodle_data()
    course = find_course(course_name, data)

    if not course:
        return {
            "found": False,
            "message": f"Course '{course_name}' not found."
        }

    assignments = course.get("assignments", [])

    if assignment_name:
        query = assignment_name.strip().lower()
        for assignment in assignments:
            title = assignment.get("title", "").strip().lower()
            if query == title or query in title:
                feedback = assignment.get("feedback", {})
                return {
                    "found": feedback.get("feedback_found", False),
                    "course_code": course["course_code"],
                    "course_name": course["course_name"],
                    "assignment_title": assignment.get("title", ""),
                    "feedback": feedback.get("content", ""),
                    "updated_at": feedback.get("updated_at", ""),
                    "message": "Feedback retrieved successfully." if feedback.get("feedback_found", False)
                    else "No feedback found for this assignment."
                }

        return {
            "found": False,
            "message": f"Assignment '{assignment_name}' not found in course '{course_name}'."
        }

    for assignment in assignments:
        feedback = assignment.get("feedback", {})
        if feedback.get("feedback_found", False):
            return {
                "found": True,
                "course_code": course["course_code"],
                "course_name": course["course_name"],
                "assignment_title": assignment.get("title", ""),
                "feedback": feedback.get("content", ""),
                "updated_at": feedback.get("updated_at", ""),
                "message": "Latest available feedback retrieved successfully."
            }

    return {
        "found": False,
        "course_code": course["course_code"],
        "course_name": course["course_name"],
        "message": "No feedback found for this course."
    }


def get_announcements(course_name):
    data = load_moodle_data()
    course = find_course(course_name, data)

    if not course:
        return {
            "found": False,
            "message": f"Course '{course_name}' not found."
        }

    announcements = course.get("announcements", [])

    return {
        "found": len(announcements) > 0,
        "course_code": course["course_code"],
        "course_name": course["course_name"],
        "announcements": announcements,
        "message": "Announcements retrieved successfully." if announcements else "No announcements found."
    }


def get_materials(course_name):
    data = load_moodle_data()
    course = find_course(course_name, data)

    if not course:
        return {
            "found": False,
            "message": f"Course '{course_name}' not found."
        }

    materials = course.get("materials", [])

    return {
        "found": len(materials) > 0,
        "course_code": course["course_code"],
        "course_name": course["course_name"],
        "materials": materials,
        "message": "Materials retrieved successfully." if materials else "No materials found."
    }


if __name__ == "__main__":
    print(get_assignments("COM6104"))
    print(get_feedback("COM6104"))
    print(get_feedback("COM6104", "Group Project Proposal"))
    print(get_announcements("COM6104"))
    print(get_materials("COM6104"))