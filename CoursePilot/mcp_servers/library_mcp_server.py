from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp.server.fastmcp import FastMCP

from tools.library_server import (
    search_books,
    search_resources,
    check_availability,
)

mcp = FastMCP(
    name="Library MCP Server",
    instructions="Provides library-related tools such as book search, resource search, and availability checking."
)


@mcp.tool()
def search_library_books(query: str) -> dict:
    """Search books by keyword."""
    return search_books(query)


@mcp.tool()
def search_library_resources(query: str) -> dict:
    """Search general library resources by keyword."""
    return search_resources(query)


@mcp.tool()
def check_library_availability(title: str) -> dict:
    """Check whether a specific title is available."""
    return check_availability(title)


@mcp.resource("library://supported-topics")
def supported_topics() -> str:
    """Return a simple list of supported library topics."""
    return (
        "Supported topics: agentic AI, workflow design, LLM applications, "
        "project writing, machine learning basics"
    )


if __name__ == "__main__":
    mcp.run()