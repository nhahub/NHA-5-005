import os
from pydantic import field_validator, model_validator
# pyrefly: ignore [missing-import]
from pydantic_settings import BaseSettings
from functools import lru_cache

# Sanitize non-boolean system DEBUG env var (e.g. Windows 'DEBUG=release') so .env is respected
if os.environ.get("DEBUG", "").strip().lower() not in ("true", "false", "1", "0", "yes", "no", "on", "off", ""):
    os.environ.pop("DEBUG", None)


class Settings(BaseSettings):
    # Application
    APP_NAME: str = "AI Restaurant Call Center"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"

    @field_validator("DEBUG", mode="before")
    @classmethod
    def _parse_debug_flag(cls, v):
        if isinstance(v, bool):
            return v
        if isinstance(v, str):
            norm = v.strip().lower()
            if norm in ("1", "true", "yes", "on", "debug", "dev", "development"):
                return True
            if norm in ("0", "false", "no", "off", "release", "prod", "production", ""):
                return False
        return bool(v)

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() in ("production", "prod")

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./restaurant_ai.db"
    DATABASE_SYNC_URL: str = "sqlite:///./restaurant_ai.db"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Security
    SECRET_KEY: str = "change-me-in-production-use-openssl-rand-hex-32"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours
    ALLOW_DEMO_AUTH: bool = True

    # CORS
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]
    CORS_ORIGIN_REGEX: str | None = (
        r"^https?://(localhost|127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3})(:\d+)?$"
    )

    # AI / LLM
    LLM_PROVIDER: str = "openai"  # openai | ollama | groq
    LLM_MODEL: str = "gpt-4o-mini"
    OPENAI_REALTIME_MODEL: str = "gpt-4o-realtime-preview"
    LLM_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    LLM_BASE_URL: str = ""  # For Ollama: http://localhost:11434/v1 | Groq: https://api.groq.com/openai/v1
    LLM_TEMPERATURE: float = 0.3
    LLM_MAX_TOKENS: int = 1024
    LLM_REASONING_EFFORT: str = "low"

    # TTS - Crisp Modern Standard Arabic (الفصحى) Prosody & Voice Tuning
    TTS_PROVIDER: str = "edge-tts"  # edge-tts | elevenlabs (elevenlabs falls back to edge-tts on failure)
    TTS_VOICE: str = "ar-SA-HamedNeural"  # Default MSA Neural Voice (ar-SA-HamedNeural | ar-SA-ZariyahNeural)
    TTS_VOICE_AR: str = "ar-SA-HamedNeural"  # Standard Arabic replies
    # +14% conversational speed eliminates sluggish pauses while preserving crystal clarity
    TTS_RATE: str = "+14%"
    TTS_PITCH: str = "+0Hz"
    TTS_AR_RATE: str = "+14%"
    TTS_AR_PITCH: str = "+0Hz"
    TTS_VOLUME: str = "+0%"
    # Optional premium voice (secrets live only in backend/.env)
    ELEVENLABS_API_KEY: str = ""
    ELEVENLABS_VOICE_ID: str = ""
    ELEVENLABS_MODEL: str = "eleven_flash_v2_5"
    ELEVENLABS_STABILITY: float = 0.42
    ELEVENLABS_SIMILARITY_BOOST: float = 0.80
    ELEVENLABS_STYLE: float = 0.35
    ELEVENLABS_SPEED: float = 1.06
    ELEVENLABS_TIMEOUT_SECONDS: float = 15.0

    # Single-restaurant deployment
    RESTAURANT_SLUG: str = ""
    CURRENCY_CODE: str = "EGP"

    # STT
    STT_PROVIDER: str = "whisper"  # whisper | web-speech-api
    STT_MODEL: str = "base"

    # Voice
    VOICE_SAMPLE_RATE: int = 16000
    VAD_THRESHOLD: float = 0.5

    # Audio Retention
    AUDIO_RETENTION_DAYS: int = 30
    TRANSCRIPT_RETENTION_DAYS: int = 90

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        """Validate critical security settings in demo, hosted_demo, and production environments."""
        env_lower = self.ENVIRONMENT.strip().lower()

        insecure_defaults = (
            "change-me-in-production-use-openssl-rand-hex-32",
            "secret",
            "changeme",
            "dev-secret-key-change-in-production",
            "voicedine-secret-key-32-chars-minimum-production-ready",
        )

        if self.is_production:
            if self.SECRET_KEY in insecure_defaults or len(self.SECRET_KEY) < 32:
                raise ValueError(
                    "Production security violation: Insecure or default SECRET_KEY cannot be used in production. "
                    "Generate a cryptographically secure 32+ character key (e.g. openssl rand -hex 32)."
                )
            if self.ALLOW_DEMO_AUTH:
                raise ValueError(
                    "Production security violation: ALLOW_DEMO_AUTH must be False in production."
                )

        if env_lower in ("demo", "hosted_demo"):
            if self.DEBUG:
                raise ValueError(
                    f"Deployment security violation: DEBUG must be False in '{self.ENVIRONMENT}' environment."
                )
            if self.ALLOW_DEMO_AUTH:
                raise ValueError(
                    f"Deployment security violation: ALLOW_DEMO_AUTH must be False in '{self.ENVIRONMENT}' environment."
                )
            if self.SECRET_KEY in insecure_defaults or len(self.SECRET_KEY) < 32:
                raise ValueError(
                    f"Deployment security violation: Insecure or default SECRET_KEY cannot be used in '{self.ENVIRONMENT}' environment. "
                    "Provide a cryptographically secure 32+ character key."
                )

        return self



    def active_api_key(self) -> str:
        """Resolve active OpenAI, Groq, or LLM API key."""
        key = (
            self.GROQ_API_KEY
            or self.LLM_API_KEY
            or self.OPENAI_API_KEY
            or os.environ.get("GROQ_API_KEY", "")
            or os.environ.get("LLM_API_KEY", "")
            or os.environ.get("OPENAI_API_KEY", "")
        )
        return key.strip() if key else ""

    def active_provider(self) -> str:
        """Resolve active AI provider (auto-detects Groq if key starts with gsk_)."""
        key = self.active_api_key()
        if key.startswith("gsk_") or self.LLM_PROVIDER.lower() == "groq":
            return "groq"
        if self.LLM_PROVIDER.lower() == "ollama":
            return "ollama"
        return "openai"

    def active_base_url(self) -> str | None:
        """Resolve OpenAI-compatible API base URL."""
        if self.LLM_BASE_URL:
            return self.LLM_BASE_URL
        provider = self.active_provider()
        if provider == "groq":
            return "https://api.groq.com/openai/v1"
        if provider == "ollama":
            return "http://localhost:11434/v1"
        return None

    def active_model(self) -> str:
        """Resolve model name appropriate for the active provider."""
        provider = self.active_provider()
        if provider == "groq":
            if not self.LLM_MODEL or self.LLM_MODEL.startswith("gpt-4"):
                return "llama-3.3-70b-versatile"
            if self.LLM_MODEL == "gpt-oss-120b":
                return "openai/gpt-oss-120b"
        return self.LLM_MODEL

    class Config:
        env_file = (
            os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"),
            ".env",
        )
        case_sensitive = True
        extra = "ignore"


@lru_cache
def get_settings() -> Settings:
    return Settings()

