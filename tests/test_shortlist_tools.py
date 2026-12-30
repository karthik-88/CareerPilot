
import pytest

from app.tools.job_shortlist import clear_shortlist, view_shortlist
from app.tools.tool_executor import execute_tool


@pytest.fixture(autouse=True)
def reset_shortlist():
    clear_shortlist()
    yield
    clear_shortlist()


def test_add_to_shortlist_through_executor():
    result = execute_tool(
        "add_to_shortlist",
        {"job_id": 101}
    )

    assert result == "Job added successfully"
    assert [job["id"] for job in view_shortlist()] == [101]


def test_view_shortlist_through_executor():
    execute_tool("add_to_shortlist", {"job_id": 101})

    result = execute_tool("view_shortlist", {})

    assert len(result) == 1
    assert result[0]["id"] == 101


def test_remove_from_shortlist_through_executor():
    execute_tool("add_to_shortlist", {"job_id": 101})

    result = execute_tool(
        "remove_from_shortlist",
        {"job_id": 101}
    )

    assert result == "Job removed successfully"
    assert view_shortlist() == []


def test_add_nonexistent_job_fails():
    with pytest.raises(ValueError, match="not found"):
        execute_tool("add_to_shortlist", {"job_id": 999})


def test_shortlist_tools_are_registered():
    assert "add_to_shortlist" in execute_tool.__globals__["available_tools"]
    assert "view_shortlist" in execute_tool.__globals__["available_tools"]
    assert "remove_from_shortlist" in execute_tool.__globals__["available_tools"]
