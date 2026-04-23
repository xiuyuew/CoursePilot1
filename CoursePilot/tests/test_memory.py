from agent.memory import load_memory, update_memory, clear_memory

def test_memory_update():
    clear_memory("test_user")
    update_memory("test_user", {"current_course": "COM6104"})
    result = load_memory("test_user")
    assert result["current_course"] == "COM6104"

def test_memory_clear():
    clear_memory("test_user")
    result = load_memory("test_user")
    assert result["current_course"] == ""