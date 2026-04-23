from tools.library_server import search_books, check_availability

def test_search_books():
    result = search_books("agentic AI")
    assert result["found"] is True
    assert "results" in result

def test_check_availability():
    result = check_availability("Building Intelligent Agents")
    assert result["found"] is True
    assert "availability" in result