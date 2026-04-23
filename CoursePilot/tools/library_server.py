#library_server.py
import json
from pathlib import Path


DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "library_data.json"


def load_library_data(file_path=DATA_PATH):
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)


def normalize_text(text):
    return text.strip().lower()


def search_books(topic):
    data = load_library_data()
    query = normalize_text(topic)
    results = []

    for resource in data.get("resources", []):
        resource_type = resource.get("resource_type", "").strip().lower()
        topics = [normalize_text(t) for t in resource.get("topic", [])]
        title = normalize_text(resource.get("title", ""))
        description = normalize_text(resource.get("description", ""))

        if resource_type == "book":
            if query in topics or query in title or query in description:
                results.append(resource)

    return {
        "found": len(results) > 0,
        "topic": topic,
        "resource_type": "Book",
        "results": results,
        "message": "Books retrieved successfully." if results else "No matching books found."
    }


def search_resources(topic):
    data = load_library_data()
    query = normalize_text(topic)
    results = []

    for resource in data.get("resources", []):
        topics = [normalize_text(t) for t in resource.get("topic", [])]
        title = normalize_text(resource.get("title", ""))
        description = normalize_text(resource.get("description", ""))

        if query in topics or query in title or query in description:
            results.append(resource)

    return {
        "found": len(results) > 0,
        "topic": topic,
        "results": results,
        "message": "Resources retrieved successfully." if results else "No matching resources found."
    }


def check_availability(title):
    data = load_library_data()
    query = normalize_text(title)

    for resource in data.get("resources", []):
        resource_title = normalize_text(resource.get("title", ""))

        if query == resource_title or query in resource_title:
            return {
                "found": True,
                "title": resource.get("title", ""),
                "author": resource.get("author", ""),
                "resource_type": resource.get("resource_type", ""),
                "availability": resource.get("availability", ""),
                "location": resource.get("location", ""),
                "message": "Availability retrieved successfully."
            }

    return {
        "found": False,
        "title": title,
        "message": "Resource not found."
    }


if __name__ == "__main__":
    print(search_books("agentic AI"))
    print(search_resources("coursework planning"))
    print(check_availability("Building Intelligent Agents"))