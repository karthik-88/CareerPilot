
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
job_search_tool = types.Tool(
    function_declarations=[
        search_jobs_declaration
    ]
)