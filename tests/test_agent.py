
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import app.llm.agent as agent


@pytest.fixture
def mock_client(monkeypatch):
    """Create a mock Gemini client."""

    client = Mock()

    monkeypatch.setattr(
        agent,
        "_get_client",
        lambda: client
    )

    return client


def test_agent_executes_function_call(mock_client, monkeypatch):
    """Verify that the agent executes Gemini's requested function."""

    function_call = SimpleNamespace(
        name="search_jobs",
        args={
            "role": "Python Developer",
            "location": "Bengaluru"
        }
    )

    original_content = SimpleNamespace(
        role="model",
        parts=[]
    )

    first_response = SimpleNamespace(
        function_calls=[function_call],
        candidates=[
            SimpleNamespace(content=original_content)
        ]
    )

    final_response = SimpleNamespace(
        text="Found two Python Developer jobs."
    )

    mock_client.models.generate_content.side_effect = [
        first_response,
        final_response
    ]

    expected_jobs = [
        {
            "id": 101,
            "role": "Python Developer",
            "company": "TechNova"
        }
    ]

    execute_mock = Mock(return_value=expected_jobs)

    monkeypatch.setattr(
        agent,
        "execute_tool",
        execute_mock
    )

    result = agent.run_agent(
        "Find Python Developer jobs in Bengaluru"
    )

    # Verify that the correct Python function was executed.
    execute_mock.assert_called_once_with(
        "search_jobs",
        {
            "role": "Python Developer",
            "location": "Bengaluru"
        }
    )

    # Verify that Gemini was called twice.
    assert mock_client.models.generate_content.call_count == 2

    # Verify that the fictional-data warning is included.
    assert "fictional sample job listings" in result
    assert "Found two Python Developer jobs." in result


def test_agent_returns_text_when_no_function_call(mock_client):
    """Verify that normal Gemini text is returned when no tool is requested."""

    first_response = SimpleNamespace(
        function_calls=None,
        text="How can I help you with your job search?"
    )

    mock_client.models.generate_content.return_value = first_response

    result = agent.run_agent("Hello CareerPilot")

    assert result == "How can I help you with your job search?"

    # Gemini should only be called once.
    assert mock_client.models.generate_content.call_count == 1


def test_agent_does_not_execute_tool_without_function_call(
    mock_client,
    monkeypatch
):
    """Verify that the executor is not called unnecessarily."""

    first_response = SimpleNamespace(
        function_calls=None,
        text="Welcome to CareerPilot!"
    )

    mock_client.models.generate_content.return_value = first_response

    execute_mock = Mock()

    monkeypatch.setattr(
        agent,
        "execute_tool",
        execute_mock
    )

    result = agent.run_agent("Hello")

    assert result == "Welcome to CareerPilot!"
    execute_mock.assert_not_called()


def test_agent_uses_system_instruction(mock_client):
    """Verify that the first Gemini request uses CareerPilot instructions."""

    first_response = SimpleNamespace(
        function_calls=None,
        text="Hello!"
    )

    mock_client.models.generate_content.return_value = first_response

    agent.run_agent("Hello")

    call_arguments = (
        mock_client.models.generate_content.call_args
    )

    config = call_arguments.kwargs["config"]

    assert (
        config.system_instruction
        == agent.CAREERPILOT_SYSTEM_INSTRUCTION
    )


def test_agent_executes_multiple_function_calls(mock_client, monkeypatch):
    """Verify that every function requested by Gemini is executed."""

    function_calls = [
        SimpleNamespace(
            name="search_jobs",
            args={
                "role": "Python Developer",
                "location": "Bengaluru"
            }
        ),
        SimpleNamespace(
            name="search_jobs",
            args={
                "role": "AI Engineer",
                "location": "Bengaluru"
            }
        )
    ]

    original_content = SimpleNamespace(
        role="model",
        parts=[]
    )

    first_response = SimpleNamespace(
        function_calls=function_calls,
        candidates=[
            SimpleNamespace(content=original_content)
        ]
    )

    final_response = SimpleNamespace(
        text="I found Python Developer and AI Engineer jobs."
    )

    mock_client.models.generate_content.side_effect = [
        first_response,
        final_response
    ]

    execute_mock = Mock(
        side_effect=[
            [{"id": 101, "role": "Python Developer"}],
            [{"id": 102, "role": "AI Engineer"}]
        ]
    )

    monkeypatch.setattr(
        agent,
        "execute_tool",
        execute_mock
    )

    result = agent.run_agent("Find Python Developer and AI Engineer jobs")

    # Both function calls must execute.
    assert execute_mock.call_count == 2

    # Verify both requested functions and their arguments.
    assert execute_mock.call_args_list[0].args == (
        "search_jobs",
        {"role": "Python Developer", "location": "Bengaluru"}
    )

    assert execute_mock.call_args_list[1].args == (
        "search_jobs",
        {"role": "AI Engineer", "location": "Bengaluru"}
    )

    # Gemini should receive both function responses.
    second_request = mock_client.models.generate_content.call_args_list[1]
    contents = second_request.kwargs["contents"]

    function_response_content = contents[2]

    assert len(function_response_content.parts) == 2

    # Final response must contain the fictional-data warning.
    assert "fictional sample job listings" in result
    assert "Python Developer and AI Engineer jobs" in result


def test_agent_handles_tool_execution_error(mock_client, monkeypatch):
    """Verify that tool errors are caught instead of crashing the agent."""

    function_call = SimpleNamespace(
        name="search_jobs",
        args={
            "role": "Python Developer",
            "location": "Bengaluru"
        }
    )

    original_content = SimpleNamespace(
        role="model",
        parts=[]
    )

    first_response = SimpleNamespace(
        function_calls=[function_call],
        candidates=[
            SimpleNamespace(content=original_content)
        ]
    )

    mock_client.models.generate_content.return_value = first_response

    execute_mock = Mock(
        side_effect=ValueError("Database connection failed")
    )

    monkeypatch.setattr(
        agent,
        "execute_tool",
        execute_mock
    )

    result = agent.run_agent("Find Python Developer jobs in Bengaluru")

    assert execute_mock.call_count == 1

    assert result == (
        "I couldn't complete one or more requested actions because "
        "a tool failed. No unverified results are being reported."
    )
    assert "fictional sample job listings" not in result
    assert mock_client.models.generate_content.call_count == 1

def test_agent_continues_after_one_tool_execution_fails(
    mock_client,
    monkeypatch
):
    """Verify that one failed tool does not stop other tool calls."""

    function_calls = [
        SimpleNamespace(
            name="search_jobs",
            args={
                "role": "Python Developer",
                "location": "Bengaluru"
            }
        ),
        SimpleNamespace(
            name="search_jobs",
            args={
                "role": "AI Engineer",
                "location": "Bengaluru"
            }
        )
    ]

    original_content = SimpleNamespace(
        role="model",
        parts=[]
    )

    first_response = SimpleNamespace(
        function_calls=function_calls,
        candidates=[
            SimpleNamespace(content=original_content)
        ]
    )

    mock_client.models.generate_content.return_value = first_response

    execute_mock = Mock(
        side_effect=[
            [
                {
                    "id": 101,
                    "role": "Python Developer",
                    "company": "TechNova"
                }
            ],
            ValueError("Database connection failed")
        ]
    )

    monkeypatch.setattr(
        agent,
        "execute_tool",
        execute_mock
    )

    result = agent.run_agent(
        "Find Python Developer and AI Engineer jobs in Bengaluru"
    )

    assert execute_mock.call_count == 2

    assert mock_client.models.generate_content.call_count == 1
    assert "No unverified results" in result



def test_agent_executes_tools_across_multiple_rounds(
    mock_client,
    monkeypatch
):
    """Verify that the agent can execute tools across separate Gemini rounds."""

    first_function_call = SimpleNamespace(
        name="search_jobs",
        args={
            "role": "Python Developer",
            "location": "Bengaluru"
        }
    )

    second_function_call = SimpleNamespace(
        name="search_jobs",
        args={
            "role": "AI Engineer",
            "location": "Bengaluru"
        }
    )

    first_model_content = SimpleNamespace(
        role="model",
        parts=[]
    )

    second_model_content = SimpleNamespace(
        role="model",
        parts=[]
    )

    first_response = SimpleNamespace(
        function_calls=[first_function_call],
        candidates=[
            SimpleNamespace(content=first_model_content)
        ]
    )

    second_response = SimpleNamespace(
        function_calls=[second_function_call],
        candidates=[
            SimpleNamespace(content=second_model_content)
        ]
    )

    final_response = SimpleNamespace(
        text="I found Python Developer and AI Engineer jobs."
    )

    mock_client.models.generate_content.side_effect = [
        first_response,
        second_response,
        final_response
    ]

    execute_mock = Mock(
        side_effect=[
            [{"id": 101, "role": "Python Developer"}],
            [{"id": 102, "role": "AI Engineer"}]
        ]
    )

    monkeypatch.setattr(
        agent,
        "execute_tool",
        execute_mock
    )

    result = agent.run_agent(
        "Find Python Developer and AI Engineer jobs in Bengaluru"
    )

    # Both tools must execute in separate rounds.
    assert execute_mock.call_count == 2

    # Gemini must be called three times:
    # First tool request, second tool request, final answer.
    assert mock_client.models.generate_content.call_count == 3

       # Verify the second Gemini request.
    second_request = mock_client.models.generate_content.call_args_list[1]
    second_history = second_request.kwargs["contents"]

    assert len(second_history) == 5
    assert len(second_history[2].parts) == 1

    # Verify the third Gemini request.
    third_request = mock_client.models.generate_content.call_args_list[2]
    third_history = third_request.kwargs["contents"]

    assert len(third_history) == 5
    assert len(third_history[2].parts) == 1
    assert len(third_history[4].parts) == 1
    assert len(third_history[4].parts) == 1

def test_agent_executes_get_job_details(mock_client, monkeypatch):
    """Verify that the agent executes the get_job_details tool."""

    function_call = SimpleNamespace(
        name="get_job_details",
        args={"job_id": 101}
    )

    original_content = SimpleNamespace(
        role="model",
        parts=[]
    )

    first_response = SimpleNamespace(
        function_calls=[function_call],
        candidates=[
            SimpleNamespace(content=original_content)
        ]
    )

    final_response = SimpleNamespace(
        text="Job 101 is a Python Developer role at TechNova."
    )

    mock_client.models.generate_content.side_effect = [
        first_response,
        final_response
    ]

    expected_details = {
        "id": 101,
        "role": "Python Developer",
        "company": "TechNova",
        "location": "Bengaluru"
    }

    execute_mock = Mock(return_value=expected_details)

    monkeypatch.setattr(
        agent,
        "execute_tool",
        execute_mock
    )

    result = agent.run_agent("Show me details of job 101")

    execute_mock.assert_called_once_with(
        "get_job_details",
        {"job_id": 101}
    )

    assert mock_client.models.generate_content.call_count == 2
    assert "fictional sample job listings" in result
    assert "Python Developer role at TechNova" in result


def test_agent_stops_at_total_tool_call_limit(mock_client, monkeypatch):
    function_calls = [
        SimpleNamespace(name="view_shortlist", args={})
        for _ in range(agent.MAX_TOOL_CALLS + 1)
    ]
    first_response = SimpleNamespace(
        function_calls=function_calls,
        candidates=[
            SimpleNamespace(content=SimpleNamespace(role="model", parts=[]))
        ],
    )
    mock_client.models.generate_content.return_value = first_response
    execute_mock = Mock(return_value=[])
    monkeypatch.setattr(agent, "execute_tool", execute_mock)

    result = agent.run_agent("Show my shortlist")

    assert execute_mock.call_count == agent.MAX_TOOL_CALLS
    assert "safe tool-execution limit" in result


def test_agent_passes_user_scope_to_shortlist_tools(mock_client, monkeypatch):
    function_call = SimpleNamespace(
        name="view_shortlist",
        args={},
    )
    first_response = SimpleNamespace(
        function_calls=[function_call],
        candidates=[
            SimpleNamespace(content=SimpleNamespace(role="model", parts=[]))
        ],
    )
    mock_client.models.generate_content.side_effect = [
        first_response,
        SimpleNamespace(text="Your shortlist is empty."),
    ]
    execute_mock = Mock(return_value=[])
    monkeypatch.setattr(agent, "execute_tool", execute_mock)

    agent.run_agent("Show my shortlist", user_id="user-123")

    execute_mock.assert_called_once_with(
        "view_shortlist",
        {},
        user_id="user-123",
    )
