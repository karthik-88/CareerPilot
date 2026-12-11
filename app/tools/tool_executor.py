
from app.tools.job_search import search_jobs


available_tools = {
    "search_jobs": search_jobs
}

# Defines the expected arguments for each available tool.
required_arguments = {
    "search_jobs": {"role", "location"}
}


def execute_tool(function_name, arguments):

    # 1. Check whether the requested tool is allowed.
    if function_name not in available_tools:
        raise ValueError(f"Unknown tool: {function_name}")

    # 2. Ensure arguments are provided as a dictionary.
    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be a dictionary")

    expected = required_arguments[function_name]
    provided = set(arguments)

    # 3. Check for missing arguments.
    missing = expected - provided
    if missing:
        raise ValueError(
            f"Missing required arguments: {', '.join(sorted(missing))}"
        )

    # 4. Check for unexpected arguments.
    unexpected = provided - expected
    if unexpected:
        raise ValueError(
            f"Unexpected arguments: {', '.join(sorted(unexpected))}"
        )

    # 5. Validate argument values.
    for name in expected:
        value = arguments[name]

        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"Argument '{name}' must be a non-empty string"
            )

    # 6. Execute the approved tool.
    function = available_tools[function_name]
    return function(**arguments)
