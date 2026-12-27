
from google.genai import types


search_jobs_declaration = types.FunctionDeclaration(
    name="search_jobs",
    description="Search fictional sample jobs by role and location.",
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "role": types.Schema(type=types.Type.STRING),
            "location": types.Schema(type=types.Type.STRING)
        },
        required=["role", "location"]
    )
)


get_job_details_declaration = types.FunctionDeclaration(
    name="get_job_details",
    description="Retrieve a fictional sample job using its job ID.",
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "job_id": types.Schema(type=types.Type.INTEGER)
        },
        required=["job_id"]
    )
)


filter_jobs_declaration = types.FunctionDeclaration(
    name="filter_jobs",
    description=(
        "Filter fictional sample jobs by role, location, experience, "
        "skills and remote preference. All supplied criteria must match."
    ),
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "role": types.Schema(type=types.Type.STRING),
            "location": types.Schema(type=types.Type.STRING),
            "experience": types.Schema(
                type=types.Type.STRING,
                description=(
                    "An exact range such as '0-1 years' or the term "
                    "'fresher'."
                ),
            ),
            "skills": types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(type=types.Type.STRING)
            ),
            "remote": types.Schema(type=types.Type.BOOLEAN)
        }
    )
)


add_to_shortlist_declaration = types.FunctionDeclaration(
    name="add_to_shortlist",
    description="Save a job to the user's shortlist using its job ID.",
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "job_id": types.Schema(type=types.Type.INTEGER)
        },
        required=["job_id"]
    )
)


view_shortlist_declaration = types.FunctionDeclaration(
    name="view_shortlist",
    description="Retrieve all jobs saved in the user's shortlist.",
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={}
    )
)


remove_from_shortlist_declaration = types.FunctionDeclaration(
    name="remove_from_shortlist",
    description="Remove a job from the user's shortlist using its job ID.",
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "job_id": types.Schema(type=types.Type.INTEGER)
        },
        required=["job_id"]
    )
)


job_search_tool = types.Tool(
    function_declarations=[
        search_jobs_declaration,
        get_job_details_declaration,
        filter_jobs_declaration,
        add_to_shortlist_declaration,
        view_shortlist_declaration,
        remove_from_shortlist_declaration
    ]
)
