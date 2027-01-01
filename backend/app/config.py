from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="INTELSYNC_", extra="ignore")

    # No default: the app must refuse to start rather than run against a guessed database.
    database_url: str
    # Used only to build the links in invitations and password resets.
    frontend_url: str = "http://localhost:5173"
    # Turn off only for local development over plain http.
    cookie_secure: bool = True
    # The interactive API page. Leave it off in production.
    api_docs: bool = False

    session_hours: int = 12
    invite_hours: int = 72
    reset_hours: int = 2

    login_window_minutes: int = 15
    login_max_failures_per_account: int = 5
    login_max_failures_per_ip: int = 30

    # --- Research. Model names live here so a retired model is a settings change, not a release.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_hard_model: str = "gemini-3.8-flash"  # second opinion when the first is unsure
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    ollama_url: str = ""  # e.g. http://localhost:11434, to run a local model
    ollama_model: str = "qwen3:4b"
    ollama_timeout: int = 600  # seconds; a model without a graphics card is slow
    serper_api_key: str = ""
    hunter_api_key: str = ""
    hunter_lookups_per_company: int = 2  # each one costs a credit

    max_pages_per_company: int = 8
    use_browser: bool = False  # open pages that need JavaScript in headless Chromium
    browser_channel: str = ""  # "msedge" or "chrome" to use an installed browser
    worker_threads: int = 2
    recheck_days: int = 60  # how old a company's research may get
    daily_rechecks: int = 50  # automatic re-checks a day, to stay inside free API limits


@lru_cache
def get_settings() -> Settings:
    return Settings()
