"""Application settings, read from environment variables (and a local .env file)."""

import os
from dataclasses import dataclass, field, fields

from dotenv import load_dotenv

_TRUE_VALUES = {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """Every field is read from the environment variable with the upper-case field name."""

    # General
    app_timezone: str = "Asia/Kolkata"
    database_url: str = "sqlite:///./storage/medisaathi.db"
    upload_dir: str = "./storage/uploads"
    max_upload_mb: int = 10
    max_files_per_upload: int = 10
    max_pdf_pages: int = 10
    cors_origins: tuple[str, ...] = ("http://localhost:5173",)
    grace_window_minutes: int = 60

    # OCR
    ocr_engine: str = "tesseract"
    tesseract_cmd: str = ""
    ocr_langs: str = "eng+hin"
    ocr_timeout_seconds: int = 60

    # LLM provider (secrets are kept out of repr so they never reach logs by accident)
    llm_provider: str = ""
    openai_api_key: str = field(default="", repr=False)
    openai_model: str = ""
    groq_api_key: str = field(default="", repr=False)
    groq_model: str = ""
    gemini_api_key: str = field(default="", repr=False)
    gemini_model: str = ""
    llm_base_url: str = ""
    llm_api_key: str = field(default="", repr=False)
    llm_model: str = ""
    llm_json_mode: str = "auto"
    llm_timeout_seconds: int = 60

    # Optional web lookup
    web_lookup_enabled: bool = False
    search_provider: str = "tavily"
    search_api_key: str = field(default="", repr=False)
    search_timeout_seconds: int = 30
    trusted_sources_file: str = "app/data/trusted_sources.json"
    lookup_cache_ttl_days: int = 7

    @classmethod
    def from_env(cls) -> "Settings":
        """Build settings from the environment. Unset or empty variables keep the default."""
        load_dotenv()  # does not override variables that are already set
        values = {}
        for f in fields(cls):
            name = f.name.upper()
            raw = os.getenv(name, "").strip()
            if not raw:
                continue
            if isinstance(f.default, bool):
                values[f.name] = raw.lower() in _TRUE_VALUES
            elif isinstance(f.default, int):
                try:
                    values[f.name] = int(raw)
                except ValueError:
                    raise ValueError(f"{name} must be a whole number") from None
            elif isinstance(f.default, tuple):
                values[f.name] = tuple(p.strip() for p in raw.split(",") if p.strip())
            else:
                values[f.name] = raw
        return cls(**values)

    def secret_values(self) -> list[str]:
        """All configured API keys, used to redact them from logs."""
        return [
            getattr(self, f.name)
            for f in fields(self)
            if f.name.endswith("_api_key") and getattr(self, f.name)
        ]
