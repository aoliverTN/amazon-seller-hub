from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # Required
    ANTHROPIC_API_KEY: str = ""
    AMAZON_AFFILIATE_TAG: str = "ollytech-20"

    # Amazon PA-API (optional — deals stored without Amazon pricing if missing)
    AMAZON_PA_API_KEY: Optional[str] = None
    AMAZON_PA_API_SECRET: Optional[str] = None
    AMAZON_PA_API_HOST: str = "webservices.amazon.com"
    AMAZON_PA_API_REGION: str = "us-east-1"

    # Amazon SP-API (optional — listing submission disabled if missing)
    AMAZON_SP_API_REFRESH_TOKEN: Optional[str] = None
    AMAZON_SP_API_CLIENT_ID: Optional[str] = None
    AMAZON_SP_API_CLIENT_SECRET: Optional[str] = None
    AMAZON_SELLER_ID: Optional[str] = None
    AMAZON_MARKETPLACE_ID: str = "ATVPDKIKX0DER"  # US

    # App
    DATABASE_URL: str = "sqlite:///./data/seller.db"
    SCHEDULER_TIMEZONE: str = "America/Chicago"
    LOG_LEVEL: str = "INFO"
    SECRET_KEY: str = "change-me-to-a-random-string"
    MIN_MARGIN_THRESHOLD: float = 0.25
    SCAN_INTERVAL_HOURS: int = 4

    model_config = {"env_file": ".env", "case_sensitive": True}

    def pa_api_configured(self) -> bool:
        return bool(self.AMAZON_PA_API_KEY and self.AMAZON_PA_API_SECRET)

    def sp_api_configured(self) -> bool:
        return bool(
            self.AMAZON_SP_API_REFRESH_TOKEN
            and self.AMAZON_SP_API_CLIENT_ID
            and self.AMAZON_SP_API_CLIENT_SECRET
            and self.AMAZON_SELLER_ID
        )


settings = Settings()
