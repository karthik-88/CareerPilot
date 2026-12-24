
from google.genai import types


search_jobs_declaration = types.FunctionDeclaration(
    name="search_jobs",
    description=(
        "Search the fictional sample job dataset "
        "using a job role and location. "
        "The results are test data, not real vacancies."
    ),
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "role": types.Schema(
                type=types.Type.STRING,
                description="Job title, such as Python Developer"
            ),
            "location": types.Schema(
                type=types.Type.STRING,
                description="City, such as Bengaluru"
            )
        },
        required=["role", "location"]
    )
)


get_job_details_declaration = types.FunctionDeclaration(
    name="get_job_details",
    description=(
        "Retrieve complete information about one job "
        "from the fictional sample job dataset using its job ID. "
        "Use this when the user asks for details about a specific job. "
        "The results are test data, not real vacancies."
    ),
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "job_id": types.Schema(
                type=types.Type.INTEGER,
                description="Unique ID of the job, such as 101"
            )
        },
        required=["job_id"]
    )
)


job_search_tool = types.Tool(
    function_declarations=[
        search_jobs_declaration,
        get_job_details_declaration
    ]
)
