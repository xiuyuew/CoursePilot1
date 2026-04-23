import json
import re
from agent.llm_client import generate_with_ollama


def normalize_text(text):
    return text.strip().lower()


def detect_course_name(user_query, memory_context=None):
    if memory_context is None:
        memory_context = {}

    query = normalize_text(user_query)

    known_courses = ["com6104", "com6101"]
    for course in known_courses:
        if course in query:
            return course.upper()

    current_course = memory_context.get("current_course", "")
    if current_course:
        return current_course

    return ""


def detect_assignment_name(user_query, memory_context=None):
    if memory_context is None:
        memory_context = {}

    query = normalize_text(user_query)

    known_assignments = [
        "group project proposal",
        "reflection report",
        "external validation report",
        "final presentation slides"
    ]

    for assignment in known_assignments:
        if assignment in query:
            return assignment.title()

    assignment_related_words = [
        "assignment", "project", "feedback", "deadline", "due", "it", "that"
    ]

    if any(word in query for word in assignment_related_words):
        current_assignment = memory_context.get("current_assignment", "")
        if current_assignment:
            return current_assignment

    return ""


def is_explicit_follow_up_query(user_query):
    query = normalize_text(user_query)

    follow_up_signals = [
        "first one",
        "second one",
        "third one",
        "first",
        "second",
        "third",
        "what about it",
        "what about that",
        "what about the second one",
        "what about the first one",
        "tell me more about it",
        "tell me more about that",
    ]

    if any(signal in query for signal in follow_up_signals):
        return True

    # 单独处理简单代词型 follow-up
    short_followup_words = ["it", "that"]
    if len(query.split()) <= 6 and any(word in query for word in short_followup_words):
        return True

    return False


def detect_follow_up_target(user_query, memory_context=None):
    if memory_context is None:
        memory_context = {}

    query = normalize_text(user_query)
    last_tool_used = memory_context.get("last_tool_used", "")
    last_library_results = memory_context.get("last_library_results", [])

    if not is_explicit_follow_up_query(user_query):
        return ""

    ordinal_words = ["first", "second", "third"]
    if any(word in query for word in ordinal_words):
        if ("library" in last_tool_used) or (isinstance(last_library_results, list) and len(last_library_results) > 0):
            return "library_resource"

    if "it" in query or "that" in query:
        if ("library" in last_tool_used) or (isinstance(last_library_results, list) and len(last_library_results) > 0):
            return "library_resource"

        if memory_context.get("current_assignment", ""):
            return "assignment"

    return ""


def build_tool_sequence(needs_moodle, needs_library):
    if needs_moodle and needs_library:
        return ["moodle", "library"]
    if needs_moodle:
        return ["moodle"]
    if needs_library:
        return ["library"]
    return []


def summarize_query(intent, course_name, assignment_name, follow_up_target, need_study_plan):
    parts = []

    if intent:
        parts.append(f"Intent: {intent}")
    if course_name:
        parts.append(f"Course: {course_name}")
    if assignment_name:
        parts.append(f"Assignment: {assignment_name}")
    if follow_up_target:
        parts.append(f"Follow-up target: {follow_up_target}")
    if need_study_plan:
        parts.append("Study plan requested")

    return " | ".join(parts)


def plan_task_rule_based(user_query, memory_context=None):
    if memory_context is None:
        memory_context = {}

    query = normalize_text(user_query)

    course_name = detect_course_name(user_query, memory_context)
    assignment_name = detect_assignment_name(user_query, memory_context)
    follow_up_target = detect_follow_up_target(user_query, memory_context)

    needs_moodle = False
    needs_library = False
    need_study_plan = False
    intent = "general_query"

    if (
        "study plan" in query
        or "plan for today" in query
        or "what should i do" in query
        or "what should i work on" in query
    ):
        need_study_plan = True

    if any(word in query for word in [
        "assignment", "feedback", "announcement", "announcements",
        "material", "materials", "notes", "deadline", "due"
    ]):
        needs_moodle = True

    if any(word in query for word in [
        "book", "books", "resource", "resources", "read", "reference", "library", "availability"
    ]):
        needs_library = True

    if follow_up_target:
        intent = "follow_up_question"
        needs_moodle = False
        needs_library = False

    if not follow_up_target:
        if needs_moodle and needs_library:
            intent = "check_and_recommend"
        elif needs_moodle:
            if "feedback" in query:
                intent = "check_feedback"
            elif "announcement" in query:
                intent = "check_announcements"
            elif "material" in query or "notes" in query:
                intent = "check_materials"
            elif "assignment" in query or "deadline" in query or "due" in query:
                intent = "check_assignments"
        elif needs_library:
            if "book" in query or "books" in query:
                intent = "search_books"
            else:
                intent = "search_resources"

    tool_sequence = build_tool_sequence(needs_moodle, needs_library)

    user_query_summary = summarize_query(
        intent=intent,
        course_name=course_name,
        assignment_name=assignment_name,
        follow_up_target=follow_up_target,
        need_study_plan=need_study_plan
    )

    return {
        "intent": intent,
        "course_name": course_name,
        "assignment_name": assignment_name,
        "needs_moodle": needs_moodle,
        "needs_library": needs_library,
        "tool_sequence": tool_sequence,
        "need_study_plan": need_study_plan,
        "follow_up_target": follow_up_target,
        "user_query_summary": user_query_summary,
        "raw_user_query": user_query
    }


def _clean_text_value(value):
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in ["none", "null", "n/a", "unknown"]:
        return ""
    return text


def _coerce_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ["true", "yes", "1"]
    return False


def _extract_json_text(raw_output):
    text = raw_output.strip()

    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).strip()
        text = re.sub(r"```$", "", text).strip()

    start = text.find("{")
    end = text.rfind("}")

    if start != -1 and end != -1 and end > start:
        return text[start:end + 1]

    return text


def _normalize_plan(plan, user_query, memory_context=None):
    if memory_context is None:
        memory_context = {}

    query_lower = user_query.lower()

    course_name = _clean_text_value(plan.get("course_name", ""))
    assignment_name = _clean_text_value(plan.get("assignment_name", ""))
    intent = _clean_text_value(plan.get("intent", ""))
    follow_up_target = _clean_text_value(plan.get("follow_up_target", ""))
    user_query_summary = _clean_text_value(plan.get("user_query_summary", ""))
    raw_user_query = _clean_text_value(plan.get("raw_user_query", user_query)) or user_query

    needs_moodle = _coerce_bool(plan.get("needs_moodle", False))
    needs_library = _coerce_bool(plan.get("needs_library", False))
    need_study_plan = _coerce_bool(plan.get("need_study_plan", False))

    tool_sequence = plan.get("tool_sequence", [])
    if not isinstance(tool_sequence, list):
        tool_sequence = []
    tool_sequence = [str(x).strip() for x in tool_sequence if str(x).strip()]

    if not course_name:
        course_name = detect_course_name(user_query, memory_context)

    if not assignment_name:
        assignment_name = detect_assignment_name(user_query, memory_context)

    detected_follow_up = detect_follow_up_target(user_query, memory_context)

    # 关键修复：只有真正检测到 follow-up，才允许 follow_up_target 生效
    if detected_follow_up:
        follow_up_target = detected_follow_up
    else:
        follow_up_target = ""

    feedback_keywords = [
        "feedback", "announcement", "material", "materials",
        "assignment", "deadline", "due"
    ]
    library_keywords = [
        "book", "books", "resource", "resources", "library", "availability"
    ]
    study_plan_keywords = [
        "study plan",
        "plan for today",
        "what should i do",
        "what should i work on"
    ]

    if any(word in query_lower for word in feedback_keywords):
        needs_moodle = True

    if any(word in query_lower for word in library_keywords):
        needs_library = True

    if any(word in query_lower for word in study_plan_keywords):
        need_study_plan = True

    if follow_up_target:
        intent = "follow_up_question"
        needs_moodle = False
        needs_library = False
        tool_sequence = []

    if not follow_up_target:
        if needs_moodle and needs_library:
            intent = "check_and_recommend"
        elif needs_moodle and "feedback" in query_lower:
            intent = "check_feedback"
        elif needs_moodle and "announcement" in query_lower:
            intent = "check_announcements"
        elif needs_moodle and ("material" in query_lower or "materials" in query_lower or "notes" in query_lower):
            intent = "check_materials"
        elif needs_moodle:
            intent = "check_assignments"
        elif needs_library and ("book" in query_lower or "books" in query_lower):
            intent = "search_books"
        elif needs_library:
            intent = "search_resources"

    if not follow_up_target:
        if needs_moodle and needs_library:
            tool_sequence = ["moodle", "library"]
        elif needs_moodle:
            tool_sequence = ["moodle"]
        elif needs_library:
            tool_sequence = ["library"]
        else:
            tool_sequence = []

    if (
        not user_query_summary
        or user_query_summary.startswith("{")
        or user_query_summary.endswith("}")
        or "results" in user_query_summary.lower()
        or "total_results" in user_query_summary.lower()
    ):
        user_query_summary = user_query

    normalized = {
        "intent": intent,
        "course_name": course_name,
        "assignment_name": assignment_name,
        "needs_moodle": needs_moodle,
        "needs_library": needs_library,
        "tool_sequence": tool_sequence,
        "need_study_plan": need_study_plan,
        "follow_up_target": follow_up_target,
        "user_query_summary": user_query_summary,
        "raw_user_query": raw_user_query,
    }

    return normalized


def plan_task(user_query, memory_context=None):
    if memory_context is None:
        memory_context = {}

    prompt = f"""
You are the planning module of an academic AI agent called CoursePilot.

Your task is to convert the user query and memory context into a JSON plan.

Return ONLY valid JSON with exactly these keys:
intent
course_name
assignment_name
needs_moodle
needs_library
tool_sequence
need_study_plan
follow_up_target
user_query_summary
raw_user_query

Important rules:
- If the user mentions feedback, announcements, materials, assignments, deadlines, or due dates, needs_moodle must be true.
- If the user mentions books, resources, library, or availability, needs_library should be true.
- If the user asks for a study plan, need_study_plan must be true.
- If the user says things like "what about the second one?" after library recommendations, follow_up_target should be "library_resource".
- Only use follow_up_target for explicit follow-up queries. Otherwise it must be an empty string.
- For a follow-up question, needs_moodle and needs_library should both be false, and tool_sequence should be [].
- If a value is unknown, use an empty string "", never use "None" or "null" as text.
- tool_sequence must be based on the booleans:
  - moodle only -> ["moodle"]
  - library only -> ["library"]
  - both -> ["moodle", "library"]
- Do not output explanations outside JSON.

Intent examples:
- check_feedback
- search_books
- check_and_recommend
- follow_up_question

Memory context:
{memory_context}

User query:
{user_query}
"""

    try:
        raw_output = generate_with_ollama(prompt)
        json_text = _extract_json_text(raw_output)
        plan = json.loads(json_text)
        return _normalize_plan(plan, user_query, memory_context)
    except Exception:
        return plan_task_rule_based(user_query, memory_context)