import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./dnsc_hub.db")
    JWT_SECRET_KEY: str = os.getenv(
        "JWT_SECRET_KEY", "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
    )
    JWT_ALGORITHM: str = "HS256"
    STARTER_HMAC_KEY: str = os.getenv("STARTER_HMAC_KEY", "it312-starter-demo-key-change-me")
    # Pinned to the official Starter Kit mock API route
    REGISTRAR_API_URL: str = os.getenv("REGISTRAR_API_URL", "http://127.0.0.1:8001/api/v1/students")
    REGISTRAR_API_KEY: str = os.getenv("REGISTRAR_API_KEY", "it312-registrar-secret-key")
    DROP_FOLDER_PATH: str = os.getenv("DROP_FOLDER_PATH", "./drop_folder")
    NAGER_DATE_BASE_URL: str = "https://date.nager.at/api/v3/PublicHolidays"


settings = Settings()