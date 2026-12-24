"""
VittiyaSpandan Configuration — Privacy-Preserving DPI Telemetry Engine.

All application settings managed via pydantic-settings with environment variable overrides.
"""

from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application configuration with sensible defaults for development."""

    # ── Project Metadata ──────────────────────────────────────────────
    PROJECT_NAME: str = "VittiyaSpandan"
    PROJECT_DESCRIPTION: str = (
        "Privacy-Preserving DPI Telemetry, Pre-Dormancy Survival "
        "& Last-Mile BC Orchestration Engine"
    )
    VERSION: str = "1.0.0"
    API_V1_PREFIX: str = "/api/v1"

    # ── Database ──────────────────────────────────────────────────────
    DATABASE_URL: str = "sqlite:///" + str(Path(__file__).resolve().parent.parent / "vittiyaspandan.db").replace("\\", "/")  # fixed location, independent of launch folder

    # ── Security / JWT ────────────────────────────────────────────────
    SECRET_KEY: str = ""  # unused in the prototype (no auth); must come from the environment in any real deployment
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # ── CORS ──────────────────────────────────────────────────────────
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]

    # ── Engine Hyperparameters ────────────────────────────────────────
    HAZARD_SCORE_THRESHOLD_PRE_DORMANT: float = 0.65
    PASS_THROUGH_RETENTION_CEILING: float = 0.10
    PASS_THROUGH_WITHDRAWAL_RATIO: float = 0.90
    TRULY_ACTIVE_MIN_TXNS_90D: int = 2
    TRULY_ACTIVE_MIN_RETENTION: float = 0.15
    INOPERATIVE_DAYS: int = 730
    PRE_DORMANT_MIN_DAYS: int = 90
    TICKET_SLA_HOURS: int = 48
    ZOMBIE_HEARTBEAT_DAYS: int = 7
    ZOMBIE_UPTIME_THRESHOLD: float = 0.20

    # ── Indian Bank IINs ──────────────────────────────────────────────
    BANK_IINS: dict[str, str] = {
        "SBI": "607152",
        "PNB": "607027",
        "BOB": "607036",
    }

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
