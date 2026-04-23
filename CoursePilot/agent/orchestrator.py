import ast
import json
import re
import time
from typing import Any

from agent.memory import load_memory, update_memory, append_history
from agent.planner import plan_task
from agent.responder import generate_response
from agent.mcp_client import call_mcp_tool


SUPPORTED_COURSES = {"COM6104", "COM6101", "COM6102", "COM6003"}

ASSIGNMENT_HINTS = [
    "assignment",
    "assignments",
    "submission",
    "submissions",
    "coursework",
    "deadline",
    "deadlines",
    "due",
]

FEEDBACK_HINTS = [
    "feedback",
    "latest feedback",
    "my feedback",
]

FEEDBACK_EXCLUSION_HINTS = [
    "study plan",
    "plan for today",
    "today plan",
    "give me a study plan",
]

RESOURCE_HINTS = [
    "recommend",
    "recommended",
    "resource",
    "resources",
    "related resource",
    "related resources",
]

ANNOUNCEMENT_HINTS = [
    "announcement",
    "announcements",
    "new announcement",
    "new announcements",
    "notice",
    "notices",
    "posted",
]

MATERIAL_HINTS = [
    "material",
    "materials",
    "learning material",
    "learning materials",
    "lecture notes",
    "notes",
    "slides",
]

FOLLOW_UP_PATTERNS = [
    ("the first one", 0),
    ("the second one", 1),
    ("the third one", 2),
    ("first", 0),
    ("1st", 0),
    ("second", 1),
    ("2nd", 1),
    ("third", 2),
    ("3rd", 2),
    ("one", 0),
    ("two", 1),
    ("three", 2),
]


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in ["none", "null", "n/a", "unknown"]:
        return ""
    return text


def _parse_possible_dict(text: str) -> Any:
    text = _clean_text(text)
    if not text:
        return {}

    try:
        return json.loads(text)
    except Exception:
        pass

    try:
        return ast.literal_eval(text)
    except Exception:
        pass

    return {"raw_text": text}


def _extract_mcp_payload(mcp_result: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(mcp_result, dict):
        return {}

    structured = mcp_result.get("structured")
    if isinstance(structured, dict):
        return structured

    content = mcp_result.get("content", [])
    if isinstance(content, list):
        for item in content:
            if isinstance(item, dict):
                return item
            if isinstance(item, str):
                parsed = _parse_possible_dict(item)
                if isinstance(parsed, dict):
                    return parsed

    return {"raw_mcp_result": mcp_result}


def _normalize_course_code(value: Any) -> str:
    text = _clean_text(value).upper()
    if not text:
        return ""

    match = re.search(r"\bCOM\d{4}\b", text)
    if not match:
        return ""

    code = match.group(0)
    return code if code in SUPPORTED_COURSES else ""


def _extract_course_code_from_query(user_query: str) -> str:
    return _normalize_course_code(user_query)


def _get_course_code(plan: dict[str, Any], memory_context: dict[str, Any]) -> str:
    course_code = _normalize_course_code(plan.get("course_code", ""))
    if course_code:
        return course_code

    course_name_like_code = _normalize_course_code(plan.get("course_name", ""))
    if course_name_like_code:
        return course_name_like_code

    return _normalize_course_code(memory_context.get("current_course", ""))


def _get_assignment_name(plan: dict[str, Any], memory_context: dict[str, Any]) -> str:
    assignment_name = _clean_text(plan.get("assignment_name", ""))
    if assignment_name:
        return assignment_name
    return _clean_text(memory_context.get("current_assignment", ""))


def _has_library_results(payload: dict[str, Any] | None) -> bool:
    if not isinstance(payload, dict):
        return False
    results = payload.get("results", [])
    return isinstance(results, list) and len(results) > 0


def _dedupe_library_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped = []
    seen = set()

    for item in results:
        if not isinstance(item, dict):
            continue

        title = _clean_text(item.get("title", "")).lower()
        author = _clean_text(item.get("author", "")).lower()
        key = (title, author)

        if key in seen:
            continue

        seen.add(key)
        deduped.append(item)

    return deduped


def _merge_library_payloads(payloads: list[dict[str, Any]]) -> dict[str, Any]:
    merged_results = []

    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        results = payload.get("results", [])
        if isinstance(results, list):
            merged_results.extend(results)

    merged_results = _dedupe_library_results(merged_results)

    return {
        "found": len(merged_results) > 0,
        "results": merged_results,
        "message": "Resources retrieved successfully." if merged_results else "No matching resources found.",
    }


def _get_feedback_text_from_moodle_payload(moodle_payload: dict[str, Any] | None) -> str:
    if not isinstance(moodle_payload, dict):
        return ""

    for key in ["feedback", "content", "message", "summary"]:
        value = _clean_text(moodle_payload.get(key, ""))
        if value:
            return value

    items = moodle_payload.get("items", [])
    if isinstance(items, list) and items:
        first = items[0] if isinstance(items[0], dict) else {}
        for key in ["feedback", "content", "message", "summary"]:
            value = _clean_text(first.get(key, ""))
            if value:
                return value

    return ""


def _get_assignment_title_from_moodle_payload(moodle_payload: dict[str, Any] | None) -> str:
    if not isinstance(moodle_payload, dict):
        return ""

    for key in ["assignment_title", "title", "assignment"]:
        value = _clean_text(moodle_payload.get(key, ""))
        if value:
            return value

    items = moodle_payload.get("items", [])
    if isinstance(items, list) and items:
        first = items[0] if isinstance(items[0], dict) else {}
        for key in ["assignment_title", "title", "assignment"]:
            value = _clean_text(first.get(key, ""))
            if value:
                return value

    return ""


def _build_library_query(
    user_query: str,
    plan: dict[str, Any],
    memory_context: dict[str, Any],
    moodle_payload: dict[str, Any] | None = None,
) -> str:
    moodle_payload = moodle_payload or {}

    user_query_lower = _clean_text(user_query).lower()
    assignment_name = _get_assignment_name(plan, memory_context).lower()
    feedback_text = _get_feedback_text_from_moodle_payload(moodle_payload).lower()

    combined = " ".join([user_query_lower, assignment_name, feedback_text]).strip()

    if "workflow" in combined or "llm" in combined:
        return "LLM workflow"
    if "agent" in combined or "agentic" in combined or "planning" in combined or "memory" in combined:
        return "agent planning"
    if "proposal" in combined or "project" in combined or "writing" in combined:
        return "project writing"

    if assignment_name:
        return assignment_name

    return user_query


def _looks_like_assignment_query(user_query: str) -> bool:
    text = _clean_text(user_query).lower()
    return any(word in text for word in ASSIGNMENT_HINTS)


def _looks_like_feedback_recommend_query(user_query: str) -> bool:
    text = _clean_text(user_query).lower()

    has_feedback = any(hint in text for hint in FEEDBACK_HINTS)
    has_resource = any(hint in text for hint in RESOURCE_HINTS)

    if not has_feedback or not has_resource:
        return False

    if "study plan" in text or "plan for today" in text:
        return False

    return True


def _looks_like_feedback_only_query(user_query: str) -> bool:
    text = _clean_text(user_query).lower()

    if not any(hint in text for hint in FEEDBACK_HINTS):
        return False

    if any(hint in text for hint in FEEDBACK_EXCLUSION_HINTS):
        return False

    if any(hint in text for hint in RESOURCE_HINTS):
        return False

    return True


def _looks_like_study_plan_query(user_query: str) -> bool:
    text = _clean_text(user_query).lower()
    return ("study plan" in text or "plan for today" in text or "today plan" in text) and "feedback" in text


def _looks_like_announcement_query(user_query: str) -> bool:
    text = _clean_text(user_query).lower()
    return any(hint in text for hint in ANNOUNCEMENT_HINTS)


def _looks_like_materials_query(user_query: str) -> bool:
    text = _clean_text(user_query).lower()
    if any(hint in text for hint in MATERIAL_HINTS):
        if any(hint in text for hint in RESOURCE_HINTS):
            return False
        return True
    return False


def _extract_follow_up_index(user_query: str) -> int:
    text = _clean_text(user_query).lower()

    for word, idx in FOLLOW_UP_PATTERNS:
        if re.search(rf"\b{re.escape(word)}\b", text):
            return idx

    match = re.search(r"\b([123])\b", text)
    if match:
        return int(match.group(1)) - 1

    return -1


def _looks_like_library_follow_up_query(user_query: str, memory_context: dict[str, Any]) -> bool:
    results = memory_context.get("last_library_results", [])
    if not isinstance(results, list) or not results:
        return False

    text = _clean_text(user_query).lower()
    if "what about" in text:
        return True
    if "tell me more" in text:
        return True
    if "the second one" in text or "the first one" in text or "the third one" in text:
        return True
    if _extract_follow_up_index(text) >= 0:
        return True

    return False


def _extract_assignment_items(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []

    for key in ["assignments", "items", "results"]:
        value = payload.get(key, [])
        if isinstance(value, list):
            return [x for x in value if isinstance(x, dict)]

    return []


def _extract_library_results(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    results = payload.get("results", [])
    if not isinstance(results, list):
        return []
    return [x for x in results if isinstance(x, dict)]


def _extract_announcements(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    announcements = payload.get("announcements", [])
    if not isinstance(announcements, list):
        return []
    return [x for x in announcements if isinstance(x, dict)]


def _extract_materials(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    materials = payload.get("materials", [])
    if not isinstance(materials, list):
        return []
    return [x for x in materials if isinstance(x, dict)]


def _build_assignments_response(payload: dict[str, Any], course_code: str) -> str:
    items = _extract_assignment_items(payload)

    if not items:
        return f"I could not find any assignment items for {course_code}."

    lines = [f"I found {len(items)} assignment item(s) for {course_code}:"]

    for idx, item in enumerate(items, start=1):
        title = _clean_text(item.get("title", "")) or f"Assignment {idx}"
        deadline = (
            _clean_text(item.get("deadline", ""))
            or _clean_text(item.get("due_at", ""))
            or _clean_text(item.get("due", ""))
        )
        status = _clean_text(item.get("status", ""))

        extra_parts = []
        if deadline:
            extra_parts.append(f"due {deadline}")
        if status:
            extra_parts.append(f"status: {status}")

        if extra_parts:
            lines.append(f"{idx}. {title} ({'; '.join(extra_parts)})")
        else:
            lines.append(f"{idx}. {title}")

    return "\n".join(lines)


def _build_feedback_response(payload: dict[str, Any], course_code: str) -> str:
    if not isinstance(payload, dict):
        return f"I could not find any feedback items for {course_code}."

    found_value = payload.get("found")
    if isinstance(found_value, bool) and not found_value:
        return f"I could not find any feedback items for {course_code}."

    feedback_text = _get_feedback_text_from_moodle_payload(payload)
    assignment_title = _get_assignment_title_from_moodle_payload(payload)

    if feedback_text and assignment_title:
        return (
            f"There is one recent feedback item for {assignment_title}. "
            f"The feedback says: {feedback_text}"
        )

    if feedback_text:
        return f"There is one recent feedback item for {course_code}. The feedback says: {feedback_text}"

    return f"I could not find any feedback items for {course_code}."


def _build_feedback_and_recommend_response(
    moodle_payload: dict[str, Any],
    library_payload: dict[str, Any],
    course_code: str,
) -> str:
    feedback_part = _build_feedback_response(moodle_payload, course_code)

    results = _extract_library_results(library_payload)
    if not results:
        return feedback_part + "\n\nI could not find related resources right now."

    lines = [feedback_part, "", "The recommended resources are:"]

    for idx, item in enumerate(results[:2], start=1):
        title = _clean_text(item.get("title", "")) or f"Resource {idx}"
        author = _clean_text(item.get("author", ""))
        resource_type = _clean_text(item.get("resource_type", ""))
        availability = _clean_text(item.get("availability", ""))
        location = _clean_text(item.get("location", ""))
        description = _clean_text(item.get("description", ""))

        head = title
        if author:
            head = f"{title} by {author}"

        details = []
        if resource_type:
            details.append(resource_type.lower())

        if availability and location:
            if availability.lower() == "available":
                details.append(f"available in {location}")
            else:
                details.append(f"{availability.lower()} in {location}")
        elif availability:
            details.append(availability.lower())
        elif location:
            details.append(f"in {location}")

        line = f"{idx}. {head}"
        if details:
            line += ", " + ", ".join(details) + "."
        else:
            line += "."

        if description:
            line += f" {description}"

        lines.append(line)

    return "\n".join(lines)


def _build_library_follow_up_response(selected_item: dict[str, Any]) -> str:
    title = _clean_text(selected_item.get("title", ""))
    author = _clean_text(selected_item.get("author", ""))
    resource_type = _clean_text(selected_item.get("resource_type", ""))
    availability = _clean_text(selected_item.get("availability", ""))
    location = _clean_text(selected_item.get("location", ""))
    description = _clean_text(selected_item.get("description", ""))

    parts = []

    head = title
    if author:
        head += f" by {author}"
    parts.append(head)

    meta = []
    if resource_type:
        meta.append(resource_type.lower())
    if availability and location:
        if availability.lower() == "available":
            meta.append(f"available in {location}")
        else:
            meta.append(f"{availability.lower()} in {location}")
    elif availability:
        meta.append(availability.lower())
    elif location:
        meta.append(f"in {location}")

    if meta:
        parts[-1] += ", " + ", ".join(meta) + "."

    if description:
        parts.append(description)

    return " ".join(parts).strip()


def _build_study_plan_response(moodle_payload: dict[str, Any], course_code: str) -> str:
    feedback_text = _get_feedback_text_from_moodle_payload(moodle_payload)
    assignment_title = _get_assignment_title_from_moodle_payload(moodle_payload) or course_code

    if not feedback_text:
        return f"I could not find enough feedback information to build a study plan for {course_code}."

    feedback_lower = feedback_text.lower()
    lines = [f"Here is a study plan for today for {assignment_title}:"]

    if "workflow" in feedback_lower:
        lines.extend([
            "1. Spend 10–15 minutes rereading the feedback and marking where the workflow is too general.",
            "2. Spend 20–30 minutes rewriting the workflow section into 3–4 clear steps.",
            "3. Spend 20–30 minutes adding one concrete example or implementation detail for each step.",
            "4. Spend 10–15 minutes checking that the revised workflow matches the problem definition and the rest of the proposal.",
            "5. If time remains, update your presentation notes or slides so they use the same revised workflow.",
        ])
        return "\n".join(lines)

    if "concise" in feedback_lower or "structure" in feedback_lower:
        lines.extend([
            "1. Spend 10–15 minutes rereading the feedback and highlighting the parts that feel too long or repetitive.",
            "2. Spend 20–30 minutes shortening your explanation into clearer and more direct points.",
            "3. Spend 20–30 minutes revising one weak section so that the interpretation is easier to follow.",
            "4. Spend 10–15 minutes check whether your final version keeps the key result but removes unnecessary detail.",
            "5. If time remains, prepare 2–3 short speaking points to explain the revised version confidently.",
        ])
        return "\n".join(lines)

    lines.extend([
        "1. Spend 10–15 minutes rereading the latest feedback and underlining the main issue.",
        "2. Spend 20–30 minutes revising the part of the work that the feedback points to most directly.",
        "3. Spend 20–30 minutes add one clearer example, explanation, or supporting detail.",
        "4. Spend 10–15 minutes compare your revised version with the original to make sure the problem was addressed.",
        "5. If time remains, make a short checklist of what still needs improvement next time.",
    ])
    return "\n".join(lines)


def _build_announcements_response(payload: dict[str, Any], course_code: str) -> str:
    announcements = _extract_announcements(payload)

    if not announcements:
        return f"I could not find any announcements for {course_code}."

    lines = [f"I found {len(announcements)} recent announcement(s) for {course_code}:"]

    for idx, item in enumerate(announcements[:3], start=1):
        title = _clean_text(item.get("title", "")) or f"Announcement {idx}"
        content = _clean_text(item.get("content", ""))
        date = _clean_text(item.get("date", "")) or _clean_text(item.get("posted_at", ""))

        line = f"{idx}. {title}"
        if date:
            line += f" ({date})"
        if content:
            line += f": {content}"
        lines.append(line)

    return "\n".join(lines)


def _build_materials_response(payload: dict[str, Any], course_code: str) -> str:
    materials = _extract_materials(payload)

    if not materials:
        return f"I could not find any learning materials for {course_code}."

    lines = [f"I found {len(materials)} learning material(s) for {course_code}:"]

    for idx, item in enumerate(materials[:3], start=1):
        title = _clean_text(item.get("title", "")) or f"Material {idx}"
        summary = _clean_text(item.get("summary", "")) or _clean_text(item.get("description", ""))
        uploaded_at = _clean_text(item.get("uploaded_at", ""))

        line = f"{idx}. {title}"
        if uploaded_at:
            line += f" ({uploaded_at})"
        if summary:
            line += f": {summary}"
        lines.append(line)

    return "\n".join(lines)


def _call_moodle_tools(
    user_query: str,
    plan: dict[str, Any],
    memory_context: dict[str, Any],
) -> dict[str, Any]:
    course_code = _get_course_code(plan, memory_context)

    if not course_code:
        return {"message": "No course code available."}

    intent = _clean_text(plan.get("intent", ""))

    if intent in ["check_feedback", "check_and_recommend", "study_plan"]:
        result = call_mcp_tool(
            "moodle",
            "get_course_feedback",
            {"course_code": course_code},
        )
        return _extract_mcp_payload(result)

    if intent == "check_announcements":
        result = call_mcp_tool(
            "moodle",
            "get_course_announcements",
            {"course_code": course_code},
        )
        return _extract_mcp_payload(result)

    if intent == "check_materials":
        result = call_mcp_tool(
            "moodle",
            "get_course_materials",
            {"course_code": course_code},
        )
        return _extract_mcp_payload(result)

    if intent == "check_assignments":
        result = call_mcp_tool(
            "moodle",
            "get_course_assignments",
            {"course_code": course_code},
        )
        return _extract_mcp_payload(result)

    result = call_mcp_tool(
        "moodle",
        "get_course_feedback",
        {"course_code": course_code},
    )
    return _extract_mcp_payload(result)


def _call_library_tools(
    user_query: str,
    plan: dict[str, Any],
    memory_context: dict[str, Any],
    moodle_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    intent = _clean_text(plan.get("intent", ""))

    primary_query = _build_library_query(user_query, plan, memory_context, moodle_payload)

    candidate_queries = [primary_query]

    for extra_query in [
        "LLM workflow",
        "workflow design",
        "agent planning",
        "agentic AI",
        "project writing",
    ]:
        if extra_query != primary_query:
            candidate_queries.append(extra_query)

    seen = set()
    candidate_queries = [q for q in candidate_queries if not (q in seen or seen.add(q))]

    collected_payloads = []

    if intent == "search_books":
        tool_name = "search_library_books"
    else:
        tool_name = "search_library_resources"

    for query in candidate_queries:
        result = call_mcp_tool(
            "library",
            tool_name,
            {"query": query},
        )
        payload = _extract_mcp_payload(result)
        collected_payloads.append(payload)

        merged_payload = _merge_library_payloads(collected_payloads)
        if len(merged_payload.get("results", [])) >= 2:
            return merged_payload

    return _merge_library_payloads(collected_payloads)


def _update_memory_after_tools(
    session_id: str,
    user_query: str,
    final_response: str,
    plan: dict[str, Any],
    tool_results: dict[str, Any],
    memory_context: dict[str, Any],
) -> dict[str, Any]:
    updated_memory = dict(memory_context) if isinstance(memory_context, dict) else {}

    course_code = _get_course_code(plan, updated_memory)
    assignment_name = _get_assignment_name(plan, updated_memory)

    if not assignment_name and isinstance(tool_results.get("moodle"), dict):
        assignment_name = _get_assignment_title_from_moodle_payload(tool_results.get("moodle"))

    if course_code:
        updated_memory["current_course"] = course_code
    if assignment_name:
        updated_memory["current_assignment"] = assignment_name

    if "library" in tool_results:
        updated_memory["last_tool_used"] = "library"
        library_payload = tool_results["library"]
        if isinstance(library_payload, dict):
            results = library_payload.get("results", [])
            if isinstance(results, list):
                updated_memory["last_library_results"] = results

    elif "moodle" in tool_results:
        updated_memory["last_tool_used"] = "moodle"

    update_memory(session_id, updated_memory)

    try:
        append_history(session_id, "user", user_query)
        append_history(session_id, "assistant", final_response)
    except Exception:
        pass

    return updated_memory


def run_coursepilot(user_query: str, session_id: str = "demo_user") -> dict[str, Any]:
    total_started = time.perf_counter()
    print(f"[PERF] RUN START   | session={session_id} | query={user_query}", flush=True)

    memory_context = load_memory(session_id)
    if not isinstance(memory_context, dict):
        memory_context = {}

    detected_course_code = _extract_course_code_from_query(user_query)
    active_course_code = detected_course_code or _normalize_course_code(memory_context.get("current_course", ""))

    # 1) assignment / deadline 类问题先走规则 shortcut
    if detected_course_code and _looks_like_assignment_query(user_query):
        plan = {
            "intent": "check_assignments",
            "needs_moodle": True,
            "needs_library": False,
            "course_code": detected_course_code,
            "course_name": detected_course_code,
            "assignment_name": "",
        }

        print(
            "[PERF] PLANNER     | skipped | "
            "intent=check_assignments | needs_moodle=True | "
            "needs_library=False | shortcut=assignment_query",
            flush=True,
        )

        tool_results: dict[str, Any] = {}

        t_moodle = time.perf_counter()
        moodle_payload = _call_moodle_tools(user_query, plan, memory_context)
        tool_results["moodle"] = moodle_payload
        print(f"[PERF] MOODLE      | took={time.perf_counter() - t_moodle:.2f}s", flush=True)

        t_resp = time.perf_counter()
        final_response = _build_assignments_response(moodle_payload, detected_course_code)
        print(
            f"[PERF] RESPONDER   | took={time.perf_counter() - t_resp:.2f}s | mode=assignment_shortcut",
            flush=True,
        )

        t_mem = time.perf_counter()
        updated_memory = _update_memory_after_tools(
            session_id=session_id,
            user_query=user_query,
            final_response=final_response,
            plan=plan,
            tool_results=tool_results,
            memory_context=memory_context,
        )
        print(f"[PERF] MEMORY      | took={time.perf_counter() - t_mem:.2f}s", flush=True)

        total_took = time.perf_counter() - total_started
        print(f"[PERF] RUN END     | total={total_took:.2f}s", flush=True)

        return {
            "plan": plan,
            "tool_results": tool_results,
            "final_response": final_response,
            "memory": updated_memory,
        }

    # 2) feedback + recommend 类问题走规则 shortcut
    if detected_course_code and _looks_like_feedback_recommend_query(user_query):
        plan = {
            "intent": "check_and_recommend",
            "needs_moodle": True,
            "needs_library": True,
            "course_code": detected_course_code,
            "course_name": detected_course_code,
            "assignment_name": "",
        }

        print(
            "[PERF] PLANNER     | skipped | "
            "intent=check_and_recommend | needs_moodle=True | "
            "needs_library=True | shortcut=feedback_recommend_query",
            flush=True,
        )

        tool_results: dict[str, Any] = {}

        t_moodle = time.perf_counter()
        moodle_payload = _call_moodle_tools(user_query, plan, memory_context)
        tool_results["moodle"] = moodle_payload
        print(f"[PERF] MOODLE      | took={time.perf_counter() - t_moodle:.2f}s", flush=True)

        t_library = time.perf_counter()
        library_payload = _call_library_tools(user_query, plan, memory_context, moodle_payload)
        tool_results["library"] = library_payload
        print(f"[PERF] LIBRARY     | took={time.perf_counter() - t_library:.2f}s", flush=True)

        t_resp = time.perf_counter()
        final_response = _build_feedback_and_recommend_response(
            moodle_payload,
            library_payload,
            detected_course_code,
        )
        print(
            f"[PERF] RESPONDER   | took={time.perf_counter() - t_resp:.2f}s | mode=feedback_recommend_shortcut",
            flush=True,
        )

        t_mem = time.perf_counter()
        updated_memory = _update_memory_after_tools(
            session_id=session_id,
            user_query=user_query,
            final_response=final_response,
            plan=plan,
            tool_results=tool_results,
            memory_context=memory_context,
        )
        print(f"[PERF] MEMORY      | took={time.perf_counter() - t_mem:.2f}s", flush=True)

        total_took = time.perf_counter() - total_started
        print(f"[PERF] RUN END     | total={total_took:.2f}s", flush=True)

        return {
            "plan": plan,
            "tool_results": tool_results,
            "final_response": final_response,
            "memory": updated_memory,
        }

    # 3) announcements 走规则 shortcut
    if active_course_code and _looks_like_announcement_query(user_query):
        plan = {
            "intent": "check_announcements",
            "needs_moodle": True,
            "needs_library": False,
            "course_code": active_course_code,
            "course_name": active_course_code,
            "assignment_name": "",
        }

        print(
            "[PERF] PLANNER     | skipped | "
            "intent=check_announcements | needs_moodle=True | "
            "needs_library=False | shortcut=announcements_query",
            flush=True,
        )

        tool_results: dict[str, Any] = {}

        t_moodle = time.perf_counter()
        moodle_payload = _call_moodle_tools(user_query, plan, memory_context)
        tool_results["moodle"] = moodle_payload
        print(f"[PERF] MOODLE      | took={time.perf_counter() - t_moodle:.2f}s", flush=True)

        t_resp = time.perf_counter()
        final_response = _build_announcements_response(moodle_payload, active_course_code)
        print(
            f"[PERF] RESPONDER   | took={time.perf_counter() - t_resp:.2f}s | mode=announcements_shortcut",
            flush=True,
        )

        t_mem = time.perf_counter()
        updated_memory = _update_memory_after_tools(
            session_id=session_id,
            user_query=user_query,
            final_response=final_response,
            plan=plan,
            tool_results=tool_results,
            memory_context=memory_context,
        )
        print(f"[PERF] MEMORY      | took={time.perf_counter() - t_mem:.2f}s", flush=True)

        total_took = time.perf_counter() - total_started
        print(f"[PERF] RUN END     | total={total_took:.2f}s", flush=True)

        return {
            "plan": plan,
            "tool_results": tool_results,
            "final_response": final_response,
            "memory": updated_memory,
        }

    # 4) materials 走规则 shortcut
    if active_course_code and _looks_like_materials_query(user_query):
        plan = {
            "intent": "check_materials",
            "needs_moodle": True,
            "needs_library": False,
            "course_code": active_course_code,
            "course_name": active_course_code,
            "assignment_name": "",
        }

        print(
            "[PERF] PLANNER     | skipped | "
            "intent=check_materials | needs_moodle=True | "
            "needs_library=False | shortcut=materials_query",
            flush=True,
        )

        tool_results: dict[str, Any] = {}

        t_moodle = time.perf_counter()
        moodle_payload = _call_moodle_tools(user_query, plan, memory_context)
        tool_results["moodle"] = moodle_payload
        print(f"[PERF] MOODLE      | took={time.perf_counter() - t_moodle:.2f}s", flush=True)

        t_resp = time.perf_counter()
        final_response = _build_materials_response(moodle_payload, active_course_code)
        print(
            f"[PERF] RESPONDER   | took={time.perf_counter() - t_resp:.2f}s | mode=materials_shortcut",
            flush=True,
        )

        t_mem = time.perf_counter()
        updated_memory = _update_memory_after_tools(
            session_id=session_id,
            user_query=user_query,
            final_response=final_response,
            plan=plan,
            tool_results=tool_results,
            memory_context=memory_context,
        )
        print(f"[PERF] MEMORY      | took={time.perf_counter() - t_mem:.2f}s", flush=True)

        total_took = time.perf_counter() - total_started
        print(f"[PERF] RUN END     | total={total_took:.2f}s", flush=True)

        return {
            "plan": plan,
            "tool_results": tool_results,
            "final_response": final_response,
            "memory": updated_memory,
        }

    # 5) library follow-up 指代问题先走规则 shortcut
    if _looks_like_library_follow_up_query(user_query, memory_context):
        results = memory_context.get("last_library_results", [])
        idx = _extract_follow_up_index(user_query)
        if idx < 0:
            idx = 1
        if isinstance(results, list) and 0 <= idx < len(results):
            selected_item = results[idx]
            plan = {
                "intent": "follow_up_question",
                "needs_moodle": False,
                "needs_library": False,
                "course_code": active_course_code,
                "course_name": active_course_code,
                "assignment_name": _clean_text(memory_context.get("current_assignment", "")),
                "follow_up_target": "library_resource",
            }

            print(
                "[PERF] PLANNER     | skipped | "
                "intent=follow_up_question | needs_moodle=False | "
                "needs_library=False | shortcut=library_follow_up_query",
                flush=True,
            )

            tool_results: dict[str, Any] = {}

            t_resp = time.perf_counter()
            final_response = _build_library_follow_up_response(selected_item)
            print(
                f"[PERF] RESPONDER   | took={time.perf_counter() - t_resp:.2f}s | mode=follow_up_pre_shortcut",
                flush=True,
            )

            t_mem = time.perf_counter()
            updated_memory = _update_memory_after_tools(
                session_id=session_id,
                user_query=user_query,
                final_response=final_response,
                plan=plan,
                tool_results=tool_results,
                memory_context=memory_context,
            )
            print(f"[PERF] MEMORY      | took={time.perf_counter() - t_mem:.2f}s", flush=True)

            total_took = time.perf_counter() - total_started
            print(f"[PERF] RUN END     | total={total_took:.2f}s", flush=True)

            return {
                "plan": plan,
                "tool_results": tool_results,
                "final_response": final_response,
                "memory": updated_memory,
            }

    # 6) study plan 问题先走规则 shortcut
    if active_course_code and _looks_like_study_plan_query(user_query):
        plan = {
            "intent": "study_plan",
            "needs_moodle": True,
            "needs_library": False,
            "course_code": active_course_code,
            "course_name": active_course_code,
            "assignment_name": "",
        }

        print(
            "[PERF] PLANNER     | skipped | "
            "intent=study_plan | needs_moodle=True | "
            "needs_library=False | shortcut=study_plan_query",
            flush=True,
        )

        tool_results: dict[str, Any] = {}

        t_moodle = time.perf_counter()
        moodle_payload = _call_moodle_tools(user_query, plan, memory_context)
        tool_results["moodle"] = moodle_payload
        print(f"[PERF] MOODLE      | took={time.perf_counter() - t_moodle:.2f}s", flush=True)

        t_resp = time.perf_counter()
        final_response = _build_study_plan_response(moodle_payload, active_course_code)
        print(
            f"[PERF] RESPONDER   | took={time.perf_counter() - t_resp:.2f}s | mode=study_plan_shortcut",
            flush=True,
        )

        t_mem = time.perf_counter()
        updated_memory = _update_memory_after_tools(
            session_id=session_id,
            user_query=user_query,
            final_response=final_response,
            plan=plan,
            tool_results=tool_results,
            memory_context=memory_context,
        )
        print(f"[PERF] MEMORY      | took={time.perf_counter() - t_mem:.2f}s", flush=True)

        total_took = time.perf_counter() - total_started
        print(f"[PERF] RUN END     | total={total_took:.2f}s", flush=True)

        return {
            "plan": plan,
            "tool_results": tool_results,
            "final_response": final_response,
            "memory": updated_memory,
        }

    # 7) feedback-only 类问题走规则 shortcut
    if detected_course_code and _looks_like_feedback_only_query(user_query):
        plan = {
            "intent": "check_feedback",
            "needs_moodle": True,
            "needs_library": False,
            "course_code": detected_course_code,
            "course_name": detected_course_code,
            "assignment_name": "",
        }

        print(
            "[PERF] PLANNER     | skipped | "
            "intent=check_feedback | needs_moodle=True | "
            "needs_library=False | shortcut=feedback_query",
            flush=True,
        )

        tool_results: dict[str, Any] = {}

        t_moodle = time.perf_counter()
        moodle_payload = _call_moodle_tools(user_query, plan, memory_context)
        tool_results["moodle"] = moodle_payload
        print(f"[PERF] MOODLE      | took={time.perf_counter() - t_moodle:.2f}s", flush=True)

        t_resp = time.perf_counter()
        final_response = _build_feedback_response(moodle_payload, detected_course_code)
        print(
            f"[PERF] RESPONDER   | took={time.perf_counter() - t_resp:.2f}s | mode=feedback_shortcut",
            flush=True,
        )

        t_mem = time.perf_counter()
        updated_memory = _update_memory_after_tools(
            session_id=session_id,
            user_query=user_query,
            final_response=final_response,
            plan=plan,
            tool_results=tool_results,
            memory_context=memory_context,
        )
        print(f"[PERF] MEMORY      | took={time.perf_counter() - t_mem:.2f}s", flush=True)

        total_took = time.perf_counter() - total_started
        print(f"[PERF] RUN END     | total={total_took:.2f}s", flush=True)

        return {
            "plan": plan,
            "tool_results": tool_results,
            "final_response": final_response,
            "memory": updated_memory,
        }

    # 其它问题继续走 planner
    t_plan = time.perf_counter()
    plan = plan_task(user_query, memory_context)

    if detected_course_code:
        plan["course_code"] = detected_course_code
        plan["course_name"] = detected_course_code

    print(
        f"[PERF] PLANNER     | took={time.perf_counter() - t_plan:.2f}s | "
        f"intent={plan.get('intent')} | needs_moodle={plan.get('needs_moodle')} | needs_library={plan.get('needs_library')}",
        flush=True,
    )

    tool_results: dict[str, Any] = {}

    follow_up_target = _clean_text(plan.get("follow_up_target", ""))
    if follow_up_target == "library_resource":
        t_resp = time.perf_counter()
        final_response = generate_response(plan, tool_results, memory_context)
        print(f"[PERF] RESPONDER   | took={time.perf_counter() - t_resp:.2f}s | mode=follow_up_shortcut", flush=True)

        t_mem = time.perf_counter()
        updated_memory = _update_memory_after_tools(
            session_id=session_id,
            user_query=user_query,
            final_response=final_response,
            plan=plan,
            tool_results=tool_results,
            memory_context=memory_context,
        )
        print(f"[PERF] MEMORY      | took={time.perf_counter() - t_mem:.2f}s", flush=True)

        total_took = time.perf_counter() - total_started
        print(f"[PERF] RUN END     | total={total_took:.2f}s", flush=True)

        return {
            "plan": plan,
            "tool_results": tool_results,
            "final_response": final_response,
            "memory": updated_memory,
        }

    moodle_payload = None

    if plan.get("needs_moodle", False):
        t_moodle = time.perf_counter()
        moodle_payload = _call_moodle_tools(user_query, plan, memory_context)
        tool_results["moodle"] = moodle_payload
        print(f"[PERF] MOODLE      | took={time.perf_counter() - t_moodle:.2f}s", flush=True)

    if plan.get("needs_library", False):
        t_library = time.perf_counter()
        library_payload = _call_library_tools(user_query, plan, memory_context, moodle_payload)
        tool_results["library"] = library_payload
        print(f"[PERF] LIBRARY     | took={time.perf_counter() - t_library:.2f}s", flush=True)

    t_resp = time.perf_counter()
    final_response = generate_response(plan, tool_results, memory_context)
    print(f"[PERF] RESPONDER   | took={time.perf_counter() - t_resp:.2f}s", flush=True)

    t_mem = time.perf_counter()
    updated_memory = _update_memory_after_tools(
        session_id=session_id,
        user_query=user_query,
        final_response=final_response,
        plan=plan,
        tool_results=tool_results,
        memory_context=memory_context,
    )
    print(f"[PERF] MEMORY      | took={time.perf_counter() - t_mem:.2f}s", flush=True)

    total_took = time.perf_counter() - total_started
    print(f"[PERF] RUN END     | total={total_took:.2f}s", flush=True)

    return {
        "plan": plan,
        "tool_results": tool_results,
        "final_response": final_response,
        "memory": updated_memory,
    }


if __name__ == "__main__":
    from agent.memory import clear_memory

    clear_memory("demo_user")

    result1 = run_coursepilot(
        "Check the latest feedback for COM6104 and recommend two related resources.",
        session_id="demo_user",
    )
    print("PLAN 1:", result1["plan"])
    print("TOOLS 1:", result1["tool_results"])
    print("RESPONSE 1:", result1["final_response"])
    print("-" * 60)

    result2 = run_coursepilot(
        "What about the second one?",
        session_id="demo_user",
    )
    print("PLAN 2:", result2["plan"])
    print("TOOLS 2:", result2["tool_results"])
    print("RESPONSE 2:", result2["final_response"])