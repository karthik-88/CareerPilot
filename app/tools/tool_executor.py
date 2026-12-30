
from app.tools.job_search import search_jobs
from app.tools.job_details import get_job_details
from app.tools.job_filter import filter_jobs
from app.tools.job_shortlist import (
    add_to_shortlist,
    view_shortlist,
    remove_from_shortlist
)


available_tools = {
    "search_jobs": search_jobs,
    "get_job_details": get_job_details,
    "filter_jobs": filter_jobs,
    "add_to_shortlist": add_to_shortlist,
    "view_shortlist": view_shortlist,
    "remove_from_shortlist": remove_from_shortlist
}


required_arguments = {
    "search_jobs": {"role", "location"},
    "get_job_details": {"job_id"},
    "filter_jobs": set(),
    "add_to_shortlist": {"job_id"},
    "view_shortlist": set(),
    "remove_from_shortlist": {"job_id"}
}


optional_arguments = {
    "search_jobs": set(),
    "get_job_details": set(),
    "filter_jobs": {
        "role", "location", "experience", "skills", "remote"
    },
    "add_to_shortlist": set(),
    "view_shortlist": set(),
    "remove_from_shortlist": set()
}


def execute_tool(function_name, arguments, *, user_id="local"):

    if function_name not in available_tools:
        raise ValueError(f"Unknown tool: {function_name}")

    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be a dictionary")

    required = required_arguments[function_name]
    allowed = required | optional_arguments[function_name]
    provided = set(arguments)

    missing = required - provided

    if missing:
        raise ValueError(
            f"Missing required arguments: {', '.join(sorted(missing))}"
        )

    unexpected = provided - allowed

    if unexpected:
        raise ValueError(
            f"Unexpected arguments: {', '.join(sorted(unexpected))}"
        )

    if function_name == "filter_jobs" and not provided:
        raise ValueError("At least one filter must be provided")

    for name, value in arguments.items():

        if name in {"role", "location", "experience"}:
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"Argument '{name}' must be a non-empty string"
                )

        elif name == "job_id":
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(
                    "Argument 'job_id' must be an integer"
                )

            if value <= 0:
                raise ValueError(
                    "Argument 'job_id' must be a positive integer"
                )

        elif name == "skills":
            if not isinstance(value, list) or not value:
                raise ValueError(
                    "Argument 'skills' must be a non-empty list"
                )

            if any(
                not isinstance(skill, str) or not skill.strip()
                for skill in value
            ):
                raise ValueError(
                    "Every skill must be a non-empty string"
                )

        elif name == "remote":
            if not isinstance(value, bool):
                raise ValueError(
                    "Argument 'remote' must be a boolean"
                )

    function = available_tools[function_name]
    if function_name in {
        "add_to_shortlist",
        "view_shortlist",
        "remove_from_shortlist",
    }:
        return function(**arguments, user_id=user_id)
    return function(**arguments)
