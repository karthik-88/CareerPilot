
import logging

from google.genai import types

from app.llm.gemini_client import _get_client, get_model_name
from app.llm.tool_declarations import job_search_tool
from app.llm.prompts import CAREERPILOT_SYSTEM_INSTRUCTION
from app.data.job_repository import job_data_mode
from app.tools.tool_executor import execute_tool

logger = logging.getLogger(__name__)

MAX_ITERATIONS = 5
MAX_TOOL_CALLS = 10


def _job_data_notice():
    if job_data_mode() == "demo":
        return (
            "NOTE: These are fictional sample job listings for testing "
            "purposes only. They are not real vacancies.\n\n"
        )
    return (
        "NOTE: These listings come from public job boards. Verify current "
        "availability and details on the employer's job page.\n\n"
    )


def run_agent(prompt, *, user_id=None, history=None):

    # Validate the user's prompt before initializing Gemini.
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Prompt must be a non-empty string.")

    prompt = prompt.strip()

    client = _get_client()

    # Store the complete conversation.
    conversation_history = [
        types.Content(
            role="model" if message["role"] == "assistant" else "user",
            parts=[types.Part.from_text(text=message["content"])],
        )
        for message in (history or [])
    ]
    conversation_history.append(
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=prompt)],
        )
    )

    tool_executed = False
    tool_failed = False
    tool_call_count = 0
    limit_reached = False

    for _ in range(MAX_ITERATIONS):

        response = client.models.generate_content(
            model=get_model_name(),
            contents=conversation_history,
            config=types.GenerateContentConfig(
                system_instruction=CAREERPILOT_SYSTEM_INSTRUCTION,
                tools=[job_search_tool],
                tool_config=types.ToolConfig(
                    function_calling_config=types.FunctionCallingConfig(
                        mode="AUTO"
                    )
                )
            )
        )

        function_calls = getattr(response, "function_calls", None)

        # If Gemini has no more tools to execute,
        # return its final response.
        if not function_calls:

            final_text = response.text or (
                "I couldn't generate a response."
            )

            if tool_executed:
                return _job_data_notice() + final_text

            return final_text

        # Validate the response before accessing its candidate content.
        candidates = response.candidates or []

        if not candidates or candidates[0].content is None:
            logger.error(
                "Gemini requested a function call but returned no candidate content."
            )
            return (
                "I couldn't process the tool request. "
                "Please try again."
            )

        # Preserve Gemini's function-call message.
        conversation_history.append(
            candidates[0].content
        )

        # Store all function responses for this round.
        function_response_parts = []

        # Execute every function requested by Gemini.
        for function_call in function_calls:

            function_name = function_call.name
            arguments = function_call.args

            if tool_call_count >= MAX_TOOL_CALLS:
                limit_reached = True
                tool_result = {
                    "error": (
                        "The request exceeded the tool-call limit. "
                        "Do not claim unexecuted actions were completed."
                    )
                }
                function_response_parts.append(
                    types.Part.from_function_response(
                        name=function_name,
                        response={"result": tool_result},
                    )
                )
                continue

            tool_call_count += 1
            logger.info("Function selected: %s", function_name)

            try:
                if user_id is None:
                    tool_result = execute_tool(function_name, arguments)
                else:
                    tool_result = execute_tool(
                        function_name,
                        arguments,
                        user_id=user_id,
                    )

                tool_executed = True

            except Exception:
                tool_failed = True
                logger.exception(
                    "Tool execution failed: %s",
                    function_name
                )

                tool_result = {
                    "error": (
                        "The requested tool could not be executed. "
                        "Explain the issue to the user. "
                        "Do not invent results."
                    )
                }

            logger.debug(
                "Tool execution completed: %s",
                function_name
            )

            # Convert the Python result into Gemini's format.
            function_response = types.Part.from_function_response(
                name=function_name,
                response={
                    "result": tool_result
                }
            )

            function_response_parts.append(function_response)

        if tool_failed:
            return (
                "I couldn't complete one or more requested actions because "
                "a tool failed. No unverified results are being reported."
            )

        if limit_reached:
            break

        # Preserve all tool responses in conversation history.
        conversation_history.append(
            types.Content(
                role="user",
                parts=function_response_parts
            )
        )

    limit_message = (
        "I reached the safe tool-execution limit and couldn't complete "
        "the request. Please narrow it and try again."
        if limit_reached
        else (
            "I reached the maximum number of tool-execution rounds "
            "and couldn't complete the request. Please try again."
        )
    )

    if tool_executed:
        return _job_data_notice() + limit_message

    return limit_message
