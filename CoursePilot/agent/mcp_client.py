import asyncio
import sys
import time
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MOODLE_SERVER_PATH = PROJECT_ROOT / "mcp_servers" / "moodle_mcp_server.py"
LIBRARY_SERVER_PATH = PROJECT_ROOT / "mcp_servers" / "library_mcp_server.py"


def _server_params(server_name: str) -> StdioServerParameters:
    if server_name == "moodle":
        return StdioServerParameters(
            command=sys.executable,
            args=[str(MOODLE_SERVER_PATH)],
        )
    if server_name == "library":
        return StdioServerParameters(
            command=sys.executable,
            args=[str(LIBRARY_SERVER_PATH)],
        )
    raise ValueError(f"Unknown MCP server: {server_name}")


async def _call_tool_async(server_name: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    started = time.perf_counter()
    print(
        f"[PERF] MCP START  | server={server_name} | tool={tool_name} | args={arguments}",
        flush=True
    )

    server_params = _server_params(server_name)

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            t_init = time.perf_counter()
            await session.initialize()
            print(
                f"[PERF] MCP INIT   | server={server_name} | tool={tool_name} | took={time.perf_counter() - t_init:.2f}s",
                flush=True
            )

            t_call = time.perf_counter()
            result = await session.call_tool(tool_name, arguments=arguments)
            print(
                f"[PERF] MCP CALL   | server={server_name} | tool={tool_name} | took={time.perf_counter() - t_call:.2f}s",
                flush=True
            )

            output: dict[str, Any] = {
                "server": server_name,
                "tool": tool_name,
                "structured": getattr(result, "structuredContent", None),
                "content": [],
            }

            for item in getattr(result, "content", []):
                text = getattr(item, "text", None)
                if text is not None:
                    output["content"].append(text)
                else:
                    output["content"].append(str(item))

            took = time.perf_counter() - started
            print(
                f"[PERF] MCP END    | server={server_name} | tool={tool_name} | total={took:.2f}s",
                flush=True
            )

            return output


def call_mcp_tool(server_name: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    started = time.perf_counter()
    result = asyncio.run(_call_tool_async(server_name, tool_name, arguments))
    took = time.perf_counter() - started
    print(
        f"[PERF] MCP TOTAL  | server={server_name} | tool={tool_name} | total={took:.2f}s",
        flush=True
    )
    return result


async def _list_tools_async(server_name: str) -> list[str]:
    started = time.perf_counter()
    print(f"[PERF] LIST START | server={server_name}", flush=True)

    server_params = _server_params(server_name)

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            t_init = time.perf_counter()
            await session.initialize()
            print(
                f"[PERF] LIST INIT  | server={server_name} | took={time.perf_counter() - t_init:.2f}s",
                flush=True
            )

            t_list = time.perf_counter()
            tools = await session.list_tools()
            print(
                f"[PERF] LIST CALL  | server={server_name} | took={time.perf_counter() - t_list:.2f}s",
                flush=True
            )

            total = time.perf_counter() - started
            print(
                f"[PERF] LIST END   | server={server_name} | total={total:.2f}s",
                flush=True
            )
            return [tool.name for tool in tools.tools]


def list_mcp_tools(server_name: str) -> list[str]:
    return asyncio.run(_list_tools_async(server_name))


if __name__ == "__main__":
    print("Moodle tools:", list_mcp_tools("moodle"))
    print("Library tools:", list_mcp_tools("library"))

    print(
        call_mcp_tool(
            "moodle",
            "get_course_feedback",
            {"course_code": "COM6104"},
        )
    )

    print(
        call_mcp_tool(
            "library",
            "search_library_resources",
            {"query": "LLM workflow"},
        )
    )