"""Environment-driven settings. No secrets hardcoded."""
import os
from functools import lru_cache


class Settings:
    def __init__(self):
        self.dev_login = os.getenv("DEV_LOGIN", "1") == "1"
        self.telegram_bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.telegram_bot_username = os.getenv("TELEGRAM_BOT_USERNAME", "")
        self.telegram_webhook_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
        self.telegram_allowlist = [
            x.strip() for x in os.getenv("TELEGRAM_ALLOWLIST", "").split(",") if x.strip()
        ]
        self.openai_base_url = os.getenv("OPENAI_BASE_URL", "https://api.groq.com/openai/v1")
        self.openai_api_key = os.getenv("OPENAI_API_KEY", "")
        self.openai_model = os.getenv("OPENAI_MODEL", "openai/gpt-oss-120b")
        self.public_base_url = os.getenv("PUBLIC_BASE_URL", "http://localhost:3000")
        self.api_base_url = os.getenv("API_BASE_URL", "http://localhost:8080")
        self.vault_master_key = os.getenv("VAULT_MASTER_KEY", "")
        self.google_client_id = os.getenv("GOOGLE_CLIENT_ID", "")
        self.google_client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "")
        self.google_redirect_uri = os.getenv(
            "GOOGLE_REDIRECT_URI", "http://localhost:8080/api/connectors/google/callback"
        )
        # SQLite for free single-container hosting (HF Spaces). Postgres also supported.
        self.database_url = os.getenv("DATABASE_URL", "sqlite:///./data/basic_instinct.db")
        self.app_domain = os.getenv("APP_DOMAIN", "localhost")
        self.resend_api_key = os.getenv("RESEND_API_KEY", "")
        self.smtp_url = os.getenv("SMTP_URL", "")
        self.session_secret = os.getenv("SESSION_SECRET", "dev-insecure-secret-change-me")
        self.cloudflare_api_token = os.getenv("CLOUDFLARE_API_TOKEN", "")
        self.invite_cap = int(os.getenv("INVITE_CAP", "25"))
        # Ortak hafiza (Hindsight REST). Anahtar kodda degil, Render env'inde.
        self.hindsight_url = os.getenv("HINDSIGHT_URL", "")
        self.hindsight_api_key = os.getenv("HINDSIGHT_API_KEY", "")


@lru_cache
def get_settings() -> Settings:
    return Settings()
