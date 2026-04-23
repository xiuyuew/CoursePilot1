from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp.server.fastmcp import FastMCP

from tools.moodle_server import (
    get_feedback,
    get_announcements,
    get_materials,
    get_assignments,
)

mcp = FastMCP(
    name="Moodle MCP Server",
    instructions="Provides coursework-related tools such as feedback, announcements, materials, and assignments."
)


@mcp.tool()
def get_course_feedback(course_code: str) -> dict:
    """Get the latest feedback for a given course code."""
    return get_feedback(course_code)


@mcp.tool()
def get_course_announcements(course_code: str) -> dict:
    """Get announcements for a given course code."""
    return get_announcements(course_code)


@mcp.tool()
def get_course_materials(course_code: str) -> dict:
    """Get learning materials for a given course code."""
    return get_materials(course_code)


@mcp.tool()
def get_course_assignments(course_code: str) -> dict:
    """Get assignments for a given course code."""
    return get_assignments(course_code)


@mcp.resource("moodle://supported-courses")
def supported_courses() -> str:
    """Return a simple list of supported Moodle-style courses."""
    return "Supported courses: COM6104, COM6101, COM6102, COM6003"


if __name__ == "__main__":
    mcp.run()