
from google.genai import types

from app.llm.gemini_client import _get_client
from app.llm.tool_declarations import job_search_tool


prompt = """
Find Python Developer jobs in Bengaluru.

Use the search_jobs function to search for these jobs.
"""


response = _get_client().models.generate_content(
    model="gemini-3.5-flash-lite",
    contents=prompt,
    config=types.GenerateContentConfig(
        tools=[job_search_tool],
        tool_config=types.ToolConfig(
            function_calling_config=types.FunctionCallingConfig(
                mode="ANY"
            )
        )
    )
)


print("Function calls:", response.function_calls)

if response.function_calls:
    function_call = response.function_calls[0]

    print("Function name:", function_call.name)
    print("Arguments:", function_call.args)
else:
    print("Gemini did not return a function call.")
