import os

os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/learnpulse_test"
)
os.environ["DATABASE_SSL"] = "false"
os.environ["GROQ_API_KEY"] = ""
