
import logging

from google.genai import types

from app.llm.gemini_client import _get_client
from app.llm.tool_declarations import job_search_tool
from app.llm.prompts import CAREERPILOT_SYSTEM_INSTRUCTION
from app.tools.tool_executor import execute_tool


logger = logging.getLogger(__name__)

MAX_ITERATIONS = 5


def run_agent(prompt):

    # Validate the user's prompt before initializing Gemini.
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Prompt must be a non-empty string.")

    prompt = prompt.strip()

    client = _get_client()

    # Store the complete conversation.
    conversation_history = [
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=prompt)]
        )
    ]

    # Track whether a tool was successfully executed.
    tool_executed = False

    # Allow Gemini to request tools over multiple rounds.
    for iteration in range(MAX_ITERATIONS):

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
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
                return (
                    "NOTE: These are fictional sample job listings "
                    "for testing purposes only. They are not real vacancies.\n\n"
                    + final_text
                )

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

            logger.info("Function selected: %s", function_name)
            logger.debug("Function arguments: %s", arguments)

            try:
                tool_result = execute_tool(
                    function_name,
                    arguments
                )

                tool_executed = True

            except Exception:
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

        # Preserve all tool responses in conversation history.
        conversation_history.append(
            types.Content(
                role="user",
                parts=function_response_parts
            )
        )

    # Stop safely if the iteration limit is reached.
    limit_message = (
        "I reached the maximum number of tool-execution rounds "
        "and couldn't complete the request. Please try again."
    )

    if tool_executed:
        return (
            "NOTE: These are fictional sample job listings "
            "for testing purposes only. They are not real vacancies.\n\n"
            + limit_message
        )

    return limit_message
