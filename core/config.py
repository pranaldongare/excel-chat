"""
Application configuration — loads settings from .env file.
"""

from dotenv import load_dotenv
from pydantic_settings import BaseSettings

load_dotenv()


class Settings(BaseSettings):
    OLLAMA_MODEL: str = "qwen3:14b"
    OLLAMA_PORT: int = 11434
    OLLAMA_BASE_URL: str = "http://localhost"

    class Config:
        env_file = ".env"
        extra = "allow"


settings = Settings()
