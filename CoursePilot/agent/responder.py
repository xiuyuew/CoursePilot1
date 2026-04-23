from typing import Any


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in ["none", "null", "n/a", "unknown"]:
        return ""
    return text


def _get_intent(plan: dict[str, Any]) -> str:
    return _clean_text(plan.get("intent", "")).lower()


def _get_raw_query(plan: dict[str, Any]) -> str:
    return _clean_text(plan.get("raw_user_query", ""))


def _get_feedback_payload(tool_results: dict[str, Any]) -> dict[str, Any]:
    payload = tool_results.get("moodle", {})
    return payload if isinstance(payload, dict) else {}


def _get_library_payload(tool_results: dict[str, Any]) -> dict[str, Any]:
    payload = tool_results.get("library", {})
    return payload if isinstance(payload, dict) else {}


def _get_feedback_text(tool_results: dict[str, Any]) -> str:
    payload = _get_feedback_payload(tool_results)
    return _clean_text(payload.get("feedback", ""))


def _get_assignment_title(plan: dict[str, Any], tool_results: dict[str, Any], memory_context: dict[str, Any]) -> str:
    payload = _get_feedback_payload(tool_results)

    assignment = _clean_text(payload.get("assignment_title", ""))
    if assignment:
        return assignment

    assignment = _clean_text(plan.get("assignment_name", ""))
    if assignment:
        return assignment

    assignment = _clean_text(memory_context.get("current_assignment", ""))
    if assignment:
        return assignment

    return "your assignment"


def _get_library_results(tool_results: dict[str, Any], memory_context: dict[str, Any]) -> list[dict[str, Any]]:
    payload = _get_library_payload(tool_results)
    results = payload.get("results", [])
    if isinstance(results, list) and results:
        return [item for item in results if isinstance(item, dict)]

    memory_results = memory_context.get("last_library_results", [])
    if isinstance(memory_results, list):
        return [item for item in memory_results if isinstance(item, dict)]

    return []


def _describe_resource(item: dict[str, Any], include_description: bool = True) -> str:
    title = _clean_text(item.get("title", "This resource"))
    author = _clean_text(item.get("author", ""))
    resource_type = _clean_text(item.get("resource_type", ""))
    location = _clean_text(item.get("location", ""))
    description = _clean_text(item.get("description", ""))

    parts = [title]

    if author:
        parts.append(f"by {author}")

    sentence = " ".join(parts)

    extras = []
    if resource_type:
        extras.append(resource_type.lower())
    if location:
        extras.append(f"available in {location}")

    if extras:
        sentence += ", " + ", ".join(extras)

    if include_description and description:
        sentence += f". {description}"

    if not sentence.endswith("."):
        sentence += "."

    return sentence


def _pick_followup_resource(raw_query: str, results: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not results:
        return None

    query = raw_query.lower()

    if "second" in query or "2nd" in query or "number 2" in query:
        return results[1] if len(results) > 1 else results[0]

    if "first" in query or "1st" in query or "number 1" in query:
        return results[0]

    if "third" in query or "3rd" in query or "number 3" in query:
        return results[2] if len(results) > 2 else results[-1]

    return results[0]


def _summarise_main_problem(feedback: str) -> str:
    feedback_lower = feedback.lower()

    if "workflow" in feedback_lower and "detail" in feedback_lower:
        return (
            "The most important problem is that your workflow needs more detail. "
            "The problem definition is clear, but the workflow section is still too general."
        )

    if "workflow" in feedback_lower and "general" in feedback_lower:
        return (
            "The most important problem is that your workflow is too general. "
            "You should make the steps more concrete and show how the workflow will be implemented."
        )

    if "problem definition" in feedback_lower and "clear" not in feedback_lower:
        return "The most important problem is that the problem definition needs to be clearer."

    if feedback:
        return f"The most important issue in the feedback is: {feedback}"

    return "I could not find a specific feedback issue to summarise."


def _build_today_study_plan(plan: dict[str, Any], tool_results: dict[str, Any], memory_context: dict[str, Any]) -> str:
    feedback = _get_feedback_text(tool_results)
    assignment_title = _get_assignment_title(plan, tool_results, memory_context)
    feedback_lower = feedback.lower()

    if "workflow" in feedback_lower and "detail" in feedback_lower:
        return (
            f"Here is a study plan for today for {assignment_title}:\n"
            f"1. Spend 10–15 minutes rereading the feedback and marking where the workflow is too general.\n"
            f"2. Spend 20–30 minutes rewriting the workflow section into 3–4 clear steps.\n"
            f"3. Spend 20–30 minutes adding one concrete example or implementation detail for each step.\n"
            f"4. Spend 10–15 minutes checking that the revised workflow matches the problem definition and the rest of the proposal.\n"
            f"5. If time remains, update your presentation notes or slides so they use the same revised workflow."
        )

    return (
        f"Here is a study plan for today for {assignment_title}:\n"
        f"1. Review the latest feedback carefully.\n"
        f"2. Identify the top 2–3 issues mentioned by the reviewer.\n"
        f"3. Revise the relevant section of the proposal.\n"
        f"4. Re-read the full draft once to check clarity and consistency.\n"
        f"5. Note any remaining points to discuss with your group."
    )


def _build_feedback_and_resources_response(
    plan: dict[str, Any],
    tool_results: dict[str, Any],
    memory_context: dict[str, Any],
) -> str:
    feedback = _get_feedback_text(tool_results)
    assignment_title = _get_assignment_title(plan, tool_results, memory_context)
    results = _get_library_results(tool_results, memory_context)

    response_lines = []

    if feedback:
        response_lines.append(
            f"There is one recent feedback item for {assignment_title}. The feedback says: {feedback}"
        )
    else:
        response_lines.append("I could not find recent feedback for this course.")

    if results:
        response_lines.append("")
        response_lines.append("The recommended resources are:")
        for i, item in enumerate(results[:2], start=1):
            response_lines.append(f"{i}. {_describe_resource(item, include_description=True)}")
    else:
        response_lines.append("")
        response_lines.append("I could not find matching related resources.")

    return "\n".join(response_lines).strip()


def _build_followup_library_response(
    plan: dict[str, Any],
    tool_results: dict[str, Any],
    memory_context: dict[str, Any],
) -> str:
    raw_query = _get_raw_query(plan)
    results = _get_library_results(tool_results, memory_context)

    picked = _pick_followup_resource(raw_query, results)
    if not picked:
        return "I could not find a specific resource to continue with."

    return _describe_resource(picked, include_description=True)


def _build_feedback_only_response(
    plan: dict[str, Any],
    tool_results: dict[str, Any],
    memory_context: dict[str, Any],
) -> str:
    raw_query = _get_raw_query(plan).lower()
    feedback = _get_feedback_text(tool_results)
    assignment_title = _get_assignment_title(plan, tool_results, memory_context)

    if "most important" in raw_query or "main problem" in raw_query or "biggest problem" in raw_query:
        return _summarise_main_problem(feedback)

    if feedback:
        return f"There is one recent feedback item for {assignment_title}. The feedback says: {feedback}"

    return "I could not find recent feedback for this course."


def _build_resource_search_response(
    plan: dict[str, Any],
    tool_results: dict[str, Any],
    memory_context: dict[str, Any],
) -> str:
    results = _get_library_results(tool_results, memory_context)
    if not results:
        return "I could not find matching resources."

    lines = ["Here are some relevant resources:"]
    for i, item in enumerate(results[:3], start=1):
        lines.append(f"{i}. {_describe_resource(item, include_description=True)}")
    return "\n".join(lines)


def _build_grounded_response(
    plan: dict[str, Any],
    tool_results: dict[str, Any] | None = None,
    memory_context: dict[str, Any] | None = None,
) -> str:
    tool_results = tool_results or {}
    memory_context = memory_context or {}

    intent = _get_intent(plan)
    raw_query = _get_raw_query(plan).lower()
    follow_up_target = _clean_text(plan.get("follow_up_target", "")).lower()

    if "study plan" in raw_query or ("today" in raw_query and "plan" in raw_query):
        return _build_today_study_plan(plan, tool_results, memory_context)

    if follow_up_target == "library_resource" or intent == "follow_up_question":
        return _build_followup_library_response(plan, tool_results, memory_context)

    if intent == "check_and_recommend":
        return _build_feedback_and_resources_response(plan, tool_results, memory_context)

    if intent == "check_feedback":
        return _build_feedback_only_response(plan, tool_results, memory_context)

    if intent in ["search_resources", "search_books"]:
        return _build_resource_search_response(plan, tool_results, memory_context)

    if intent == "check_announcements":
        payload = tool_results.get("moodle", {})
        announcements = payload.get("announcements", []) if isinstance(payload, dict) else []
        if announcements:
            return f"I found {len(announcements)} recent announcement(s) for this course."
        return "I could not find recent announcements for this course."

    if intent == "check_materials":
        payload = tool_results.get("moodle", {})
        materials = payload.get("materials", []) if isinstance(payload, dict) else []
        if materials:
            return f"I found {len(materials)} course material item(s)."
        return "I could not find course materials."

    if intent == "check_assignments":
        payload = tool_results.get("moodle", {})
        assignments = payload.get("assignments", []) if isinstance(payload, dict) else []
        if assignments:
            return f"I found {len(assignments)} assignment item(s) for this course."
        return "I could not find assignment information."

    if "most important" in raw_query and "feedback" in raw_query:
        return _build_feedback_only_response(plan, tool_results, memory_context)

    feedback = _get_feedback_text(tool_results)
    if feedback:
        return f"The latest feedback says: {feedback}"

    return "I could not generate a detailed response for this request."


def generate_response(
    plan: dict[str, Any],
    tool_results: dict[str, Any] | None = None,
    memory_context: dict[str, Any] | None = None,
) -> str:
    return _build_grounded_response(plan, tool_results, memory_context)