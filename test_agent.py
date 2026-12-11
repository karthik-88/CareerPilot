from app.llm.agent import run_agent

result = run_agent(
    "Find Python Developer jobs in Bengaluru"
)

print("\nAgent result:")
print(result)
