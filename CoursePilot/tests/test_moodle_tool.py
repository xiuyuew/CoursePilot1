from tools.moodle_server import get_feedback, get_announcements

def test_get_feedback():
    result = get_feedback("COM6104")
    assert result["found"] is True
    assert "feedback" in result

def test_get_announcements():
    result = get_announcements("COM6104")
    assert result["found"] is True
    assert "announcements" in result