"""All settings come from environment variables or the .env file. See .env.example."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str
    session_secret: str
    demo_password: str = "clem-demo"
    app_timezone: str = "Asia/Kolkata"
    display_currency: str = "USD"
    cookie_secure: bool = False
    log_level: str = "INFO"
    demo_mode: bool = False  # allows "Start the day again", which clears the day, and "The lender does not pay"

    # Language model (optional). Any of the three keys may be empty.
    groq_api_key_1: str = ""
    groq_api_key_2: str = ""
    groq_api_key_3: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_small_model: str = "openai/gpt-oss-20b"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    agent_enabled: bool = True
    agent_max_tool_calls: int = 8
    agent_max_seconds: int = 60

    # auto = Chronos when it is installed, otherwise the simple forecast
    forecaster: str = "auto"
    chronos_model: str = "amazon/chronos-3-small"

    learning_min_examples: int = 30

    @property
    def groq_keys(self) -> list[str]:
        keys = (self.groq_api_key_1, self.groq_api_key_2, self.groq_api_key_3)
        return [k.strip() for k in keys if k.strip()]

    @property
    def sqlalchemy_url(self) -> str:
        """Accept the plain URL that Neon and other hosts give."""
        for prefix in ("postgresql://", "postgres://"):
            if self.database_url.startswith(prefix):
                return "postgresql+psycopg://" + self.database_url[len(prefix):]
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
