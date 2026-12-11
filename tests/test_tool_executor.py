
import pytest

from app.tools.tool_executor import execute_tool


def test_execute_valid_tool():
    result = execute_tool(
        "search_jobs",
        {"role": "Python Developer", "location": "Bengaluru"}
    )

    assert len(result) == 2
    assert result[0]["id"] == 101
    assert result[1]["id"] == 104


def test_unknown_tool():
    with pytest.raises(ValueError, match="Unknown tool"):
        execute_tool("delete_database", {})


def test_arguments_must_be_dictionary():
    with pytest.raises(ValueError, match="must be a dictionary"):
        execute_tool("search_jobs", None)


def test_missing_required_argument():
    with pytest.raises(ValueError, match="Missing required arguments: location"):
        execute_tool("search_jobs", {"role": "Python Developer"})


def test_unexpected_argument():
    with pytest.raises(ValueError, match="Unexpected arguments: salary"):
        execute_tool(
            "search_jobs",
            {
                "role": "Python Developer",
                "location": "Bengaluru",
                "salary": 1000000
            }
        )


def test_role_must_be_string():
    with pytest.raises(ValueError, match="Argument 'role'"):
        execute_tool(
            "search_jobs",
            {"role": 123, "location": "Bengaluru"}
        )


def test_location_must_be_string():
    with pytest.raises(ValueError, match="Argument 'location'"):
        execute_tool(
            "search_jobs",
            {"role": "Python Developer", "location": 123}
        )


def test_role_cannot_be_empty():
    with pytest.raises(ValueError, match="Argument 'role'"):
        execute_tool(
            "search_jobs",
            {"role": "   ", "location": "Bengaluru"}
        )


def test_location_cannot_be_empty():
    with pytest.raises(ValueError, match="Argument 'location'"):
        execute_tool(
            "search_jobs",
            {"role": "Python Developer", "location": ""}
        )
