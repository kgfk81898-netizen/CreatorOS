from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "CreatorOS"
    environment: str = "development"
    database_url: str = "sqlite+aiosqlite:///./data/creatoros.db"
    api_key: str = "change-me"
    public_signup_enabled: bool = False
    fal_key: str = ""
    fal_video_endpoint: str = ""
    luma_api_key: str = ""
    minimax_api_key: str = ""
    elevenlabs_api_key: str = ""
    sync_api_key: str = ""
    runway_api_key: str = ""
    comfyui_base_url: str = ""
    comfyui_api_key: str = ""
    comfy_router_api_key: str = ""
    comfyui_timeout_seconds: int = 30
    brave_search_api_key: str = ""
    brave_search_timeout_seconds: int = 20
    litellm_base_url: str = ""
    litellm_api_key: str = ""
    litellm_model: str = ""
    litellm_model_research: str = ""
    litellm_model_writing: str = ""
    litellm_model_creative: str = ""
    litellm_model_planning: str = ""
    litellm_model_review: str = ""
    litellm_model_visual: str = ""
    litellm_model_environment: str = ""
    litellm_model_animation: str = ""
    litellm_model_audio: str = ""
    litellm_timeout_seconds: int = 180
    elevenlabs_model_id: str = "eleven_multilingual_v2"
    # Local agent inference: no provider API key or paid cloud account required.
    # Leave the URL empty to use the explicitly-labelled deterministic mock mode.
    openhands_base_url: str = ""
    openhands_api_key: str = ""
    openhands_model: str = "openhands_maintenance"
    openhands_timeout_seconds: int = 1800
    render_api_key: str = ""
    render_workflow_slug: str = ""
    ollama_base_url: str = ""
    ollama_model: str = "qwen2.5:14b-instruct"
    ollama_timeout_seconds: int = 1800
    ollama_num_ctx: int = 16384
    media_storage_dir: str = "./data/media"
    media_max_bytes: int = 2000000000
    ffmpeg_binary: str = "ffmpeg"
    ffprobe_binary: str = "ffprobe"
    assembly_timeout_seconds: int = 7200
    temporal_address: str = "localhost:7233"
    temporal_namespace: str = "default"
    temporal_task_queue: str = "creatoros-production"
    model_config = SettingsConfigDict(env_prefix="CREATOROS_", env_file=".env", extra="ignore")

settings = Settings()
