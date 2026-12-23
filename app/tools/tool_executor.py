
from app.tools.job_search import search_jobs
from app.tools.job_details import get_job_details


# Allowlist of functions Gemini is permitted to execute.
available_tools = {
    "search_jobs": search_jobs,
    "get_job_details": get_job_details
}


# Expected arguments for each available tool.
required_arguments = {
    "search_jobs": {"role", "location"},
    "get_job_details": {"job_id"}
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

        if name in {"role", "location"}:
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"Argument '{name}' must be a non-empty string"
                )

        elif name == "job_id":
            # bool is a subclass of int in Python,
            # so explicitly reject boolean values.
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(
                    "Argument 'job_id' must be an integer"
                )

            if value <= 0:
                raise ValueError(
                    "Argument 'job_id' must be a positive integer"
                )

    # 6. Execute the approved tool.
    function = available_tools[function_name]
    return function(**arguments)
