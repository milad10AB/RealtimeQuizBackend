from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # Database settings
    database_url: str = "postgresql+asyncpg://user:password@localhost:5432/quiz_game"

    # Redis settings
    redis_url: str = "redis://localhost:6379"

    # Game settings
    question_time_limit: int = 10  # seconds
    total_questions: int = 11

    # Server settings
    host: str = "0.0.0.0"
    port: int = 8000

    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()
