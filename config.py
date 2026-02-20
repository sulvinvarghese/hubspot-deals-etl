"""
Configuration Management
Environment-based configuration for dev / staging / production.
All sensitive values come from environment variables / .env file.
"""

import os
from typing import Dict, Any
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Base configuration shared across all environments."""

    # ---- Flask ----
    SECRET_KEY: str = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-prod")
    DEBUG: bool = os.environ.get("FLASK_DEBUG", "False").lower() == "true"
    HOST: str = os.environ.get("HOST", "0.0.0.0")
    PORT: int = int(os.environ.get("PORT", 5200))

    # ---- PostgreSQL ----
    DB_HOST: str = os.environ.get("DB_HOST", "localhost")
    DB_PORT: int = int(os.environ.get("DB_PORT", 5432))
    DB_NAME: str = os.environ.get("DB_NAME", "hubspot_deals_data")
    DB_USER: str = os.environ.get("DB_USER", "postgres")
    DB_PASSWORD: str = os.environ.get("DB_PASSWORD", "password123")
    DB_SCHEMA: str = os.environ.get("DB_SCHEMA", "public")

    # Connection pooling
    DB_POOL_SIZE: int = int(os.environ.get("DB_POOL_SIZE", 10))
    DB_MAX_OVERFLOW: int = int(os.environ.get("DB_MAX_OVERFLOW", 20))
    DB_POOL_TIMEOUT: int = int(os.environ.get("DB_POOL_TIMEOUT", 30))
    DB_POOL_RECYCLE: int = int(os.environ.get("DB_POOL_RECYCLE", 3600))

    @classmethod
    def get_database_url(cls) -> str:
        return (
            f"postgresql://{cls.DB_USER}:{cls.DB_PASSWORD}"
            f"@{cls.DB_HOST}:{cls.DB_PORT}/{cls.DB_NAME}"
        )

    # ---- DLT Pipeline ----
    DLT_PIPELINE_NAME: str = os.environ.get(
        "DLT_PIPELINE_NAME", "hubspot_deals_etl"
    )
    DLT_WORKING_DIR: str = os.environ.get("DLT_WORKING_DIR", ".dlt")
    DLT_RUNTIME_ENV: str = os.environ.get("DLT_RUNTIME_ENV", "development")

    # ---- HubSpot API ----
    HUBSPOT_API_BASE_URL: str = os.environ.get(
        "HUBSPOT_API_BASE_URL", "https://api.hubapi.com"
    )
    HUBSPOT_API_TIMEOUT: int = int(os.environ.get("HUBSPOT_API_TIMEOUT", 30))
    HUBSPOT_API_RATE_LIMIT: int = int(
        os.environ.get("HUBSPOT_API_RATE_LIMIT", 150)
    )
    HUBSPOT_RETRY_ATTEMPTS: int = int(
        os.environ.get("HUBSPOT_RETRY_ATTEMPTS", 3)
    )
    HUBSPOT_RETRY_DELAY: int = int(os.environ.get("HUBSPOT_RETRY_DELAY", 1))

    # ---- Operational settings ----
    MAX_CONCURRENT_SCANS: int = int(os.environ.get("MAX_CONCURRENT_SCANS", 5))
    SCAN_TIMEOUT_HOURS: int = int(os.environ.get("SCAN_TIMEOUT_HOURS", 24))
    DEFAULT_BATCH_SIZE: int = int(os.environ.get("DEFAULT_BATCH_SIZE", 100))
    CLEANUP_DAYS: int = int(os.environ.get("CLEANUP_DAYS", 7))

    # ---- Logging ----
    LOG_LEVEL: str = os.environ.get("LOG_LEVEL", "INFO")

    # ---- CORS ----
    CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "*")

    @classmethod
    def get_extraction_config(cls) -> Dict[str, Any]:
        """Return config dict consumed by ExtractionService."""
        return {
            "db_host": cls.DB_HOST,
            "db_port": cls.DB_PORT,
            "db_name": cls.DB_NAME,
            "db_user": cls.DB_USER,
            "db_password": cls.DB_PASSWORD,
            "db_schema": cls.DB_SCHEMA,
            "pipeline_name": cls.DLT_PIPELINE_NAME,
            "working_dir": cls.DLT_WORKING_DIR,
            "hubspot_api_base_url": cls.HUBSPOT_API_BASE_URL,
            "hubspot_api_timeout": cls.HUBSPOT_API_TIMEOUT,
            "hubspot_retry_attempts": cls.HUBSPOT_RETRY_ATTEMPTS,
        }


class DevelopmentConfig(Config):
    DEBUG = True
    LOG_LEVEL = "DEBUG"
    MAX_CONCURRENT_SCANS = 2
    CORS_ORIGINS = ["*"]


class StagingConfig(Config):
    DEBUG = False
    LOG_LEVEL = "INFO"
    DB_NAME = os.environ.get("DB_NAME", "hubspot_deals_stage")
    MAX_CONCURRENT_SCANS = 5


class ProductionConfig(Config):
    DEBUG = False
    LOG_LEVEL = "WARNING"
    DB_POOL_SIZE = 20
    DB_MAX_OVERFLOW = 40
    MAX_CONCURRENT_SCANS = 10

    @classmethod
    def validate_production_config(cls):
        required = ["SECRET_KEY", "DB_PASSWORD"]
        missing = [v for v in required if not os.environ.get(v)]
        if missing:
            raise ValueError(
                f"Missing required environment variables: {missing}"
            )


class TestingConfig(Config):
    TESTING = True
    DB_NAME = os.environ.get("TEST_DB_NAME", "hubspot_deals_test")
    LOG_LEVEL = "DEBUG"


config_map = {
    "development": DevelopmentConfig,
    "staging": StagingConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}


def get_config(env: str = None) -> Config:
    if not env:
        env = os.environ.get("FLASK_ENV", "development")
    return config_map.get(env, DevelopmentConfig)