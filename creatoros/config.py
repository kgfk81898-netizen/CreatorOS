from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "CreatorOS"
    environment: str = "development"
    database_url: str = "sqlite+aiosqlite:///./data/creatoros.db"
    api_key: str = "change-me"
    fal_key: str = ""
    fal_video_endpoint: str = ""
    model_config = SettingsConfigDict(env_prefix="CREATOROS_", env_file=".env", extra="ignore")

settings = Settings()
