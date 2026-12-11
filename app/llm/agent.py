
from google.genai import types

from app.llm.gemini_client import _get_client
from app.llm.tool_declarations import job_search_tool
from app.tools.tool_executor import execute_tool

from app.llm.prompts import CAREERPILOT_SYSTEM_INSTRUCTION

def run_agent(prompt):

    client = _get_client()

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=CAREERPILOT_SYSTEM_INSTRUCTION,
            tools=[job_search_tool],
            tool_config=types.ToolConfig(
            function_calling_config=types.FunctionCallingConfig(
            mode="ANY"
            )
        )
    )
    )

    function_calls = response.function_calls

    if not function_calls:
        return response.text

    # Store all function responses here.
    function_response_parts = []

    # Execute every function requested by Gemini.
    for function_call in function_calls:

        function_name = function_call.name
        arguments = function_call.args

        print("Function selected:", function_name)
        print("Arguments received:", arguments)

        try:
            tool_result = execute_tool(function_name, arguments)

        except Exception as error:
            print(f"Tool execution failed: {error}")

            tool_result = {
                "error": (
                "The requested tool could not be executed. "
                "Explain the issue to the user. "
                "Do not invent results."
                )
            }

        print("Tool execution result:", tool_result)

        # Convert the Python result into Gemini's format.
        function_response = types.Part.from_function_response(
            name=function_name,
            response={
                "result": tool_result
            }
        )

        function_response_parts.append(function_response)

    # Send all function results back to Gemini.
    final_response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=[
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=prompt)]
            ),
            response.candidates[0].content,
            types.Content(
                role="user",
                parts=function_response_parts
            )
        ],
        config=types.GenerateContentConfig(
            system_instruction=CAREERPILOT_SYSTEM_INSTRUCTION
        )
    )

    return (
        "NOTE: These are fictional sample job listings "
        "for testing purposes only. They are not real vacancies.\n\n"
        + final_response.text
    )
