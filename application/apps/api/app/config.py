from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    dev_login: bool = True

    telegram_bot_token: str = ""
    telegram_bot_username: str = ""
    telegram_webhook_secret: str = ""
    telegram_allowlist: str = ""

    openai_base_url: str = "https://openrouter.ai/api/v1"
    openai_api_key: str = ""
    openai_model: str = "deepseek/deepseek-chat"

    public_base_url: str = "http://localhost:3000"
    api_base_url: str = "http://localhost:8080"
    worker_url: str = "http://worker:8081"

    vault_master_key: str = ""
    database_url: str = "postgresql+psycopg://instinct:instinct@postgres:5432/instinct"

    app_domain: str = "localhost"
    resend_api_key: str = ""
    smtp_url: str = ""

    google_client_id: str = ""
    google_client_secret: str = ""
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    linear_client_id: str = ""
    linear_client_secret: str = ""
    notion_client_id: str = ""
    notion_client_secret: str = ""
    github_client_id: str = ""
    github_client_secret: str = ""
    slack_client_id: str = ""
    slack_client_secret: str = ""
    slack_signing_secret: str = ""
    granola_client_id: str = ""
    granola_client_secret: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
