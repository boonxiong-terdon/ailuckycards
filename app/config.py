"""Application configuration via environment variables."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    APP_NAME: str = "智享家AILuckyCards"
    DEBUG: bool = True
    SECRET_KEY: str = "change-me-to-a-random-secret-key"

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://lucky:lucky_pass@localhost:5432/luckycards"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Celery
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    # WeChat Pay
    WXPAY_APPID: str = ""
    WXPAY_MCHID: str = ""
    WXPAY_API_KEY: str = ""
    WXPAY_API_V3_KEY: str = ""
    WXPAY_MCH_SERIAL_NO: str = ""
    WXPAY_PRIVATE_KEY_PATH: str = ""
    WXPAY_NOTIFY_URL: str = ""

    # AI Service
    AI_API_URL: str = "http://ai-service:8000"
    AI_API_KEY: str = "mock-ai-key"

    # DeepSeek
    DEEPSEEK_API_KEY: str = "sk-87795e1ad203466ba5a9f525fed2becf"
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com/v1"
    DEEPSEEK_MODEL: str = "deepseek-chat"


settings = Settings()
