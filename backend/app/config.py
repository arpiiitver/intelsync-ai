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

    session_hours: int = 12
    invite_hours: int = 72
    reset_hours: int = 2

    login_window_minutes: int = 15
    login_max_failures_per_account: int = 5
    login_max_failures_per_ip: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
