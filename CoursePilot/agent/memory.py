#memory.py
MEMORY_STORE = {}


def create_empty_memory():
    return {
        "current_course": "",
        "current_assignment": "",
        "last_user_goal": "",
        "last_tool_used": "",
        "last_tool_result_summary": "",
        "last_library_results": [],
        "dialogue_history": []
    }


def load_memory(session_id="default"):
    if session_id not in MEMORY_STORE:
        MEMORY_STORE[session_id] = create_empty_memory()
    return MEMORY_STORE[session_id]


def update_memory(session_id="default", new_data=None):
    if new_data is None:
        new_data = {}

    memory = load_memory(session_id)

    for key, value in new_data.items():
        if key in memory:
            memory[key] = value

    return memory


def append_history(session_id="default", role="", content=""):
    memory = load_memory(session_id)

    memory["dialogue_history"].append({
        "role": role,
        "content": content
    })

    # 只保留最近 10 条，防止历史无限增长
    memory["dialogue_history"] = memory["dialogue_history"][-10:]

    return memory


def clear_memory(session_id="default"):
    MEMORY_STORE[session_id] = create_empty_memory()
    return MEMORY_STORE[session_id]


if __name__ == "__main__":
    print("Initial memory:")
    print(load_memory("demo_user"))

    update_memory("demo_user", {
        "current_course": "COM6104",
        "current_assignment": "Group Project Proposal",
        "last_user_goal": "check feedback",
        "last_tool_used": "moodle",
        "last_tool_result_summary": "One feedback item found for Group Project Proposal."
    })

    append_history("demo_user", "user", "Check whether COM6104 has any new feedback.")
    append_history("demo_user", "assistant", "There is one recent feedback item for Group Project Proposal.")

    print("\nUpdated memory:")
    print(load_memory("demo_user"))

    clear_memory("demo_user")
    print("\nCleared memory:")
    print(load_memory("demo_user"))