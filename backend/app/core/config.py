from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BASE_DIR / ".env", BASE_DIR.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = "development"
    app_name: str = "deepseek-chat"
    app_version: str = "1.0.0"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    database_url: str = "mysql+asyncmy://root:root@127.0.0.1:3306/deepseek_chat?charset=utf8mb4"
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_echo: bool = False

    jwt_secret: str = "dev-secret-change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    cookie_secure: bool = False

    llm_provider: str = "deepseek"
    llm_api_base_url: str = "https://api.deepseek.com"
    llm_api_key: str = ""
    llm_model_flash_id: str = "deepseek-v4-flash"
    llm_model_v4pro_id: str = "deepseek-v4-pro"
    llm_send_thinking_param: bool = True
    llm_connect_timeout_seconds: float = 10.0
    llm_read_timeout_seconds: float = 300.0
    llm_max_retries: int = 2
    llm_retry_backoff_seconds: float = 0.5

    chat_max_input_chars: int = 16000
    chat_history_max_messages: int = 20
    chat_history_max_tokens: int = 24000
    stream_checkpoint_interval_seconds: float = 2.0
    stream_stale_seconds: int = 120
    sse_heartbeat_seconds: float = 15.0

    search_provider: str = "bing"
    search_api_key: str = ""
    search_base_url: str = "https://www.bing.com"
    search_top_k: int = 5
    search_timeout_seconds: float = 8.0
    search_snippet_max_chars: int = 500

    fake_llm_delay_ms: int = 25

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def sync_database_url(self) -> str:
        """Alembic 使用的同步数据库 URL。"""
        url = self.database_url
        return url.replace("+asyncmy", "+pymysql").replace("+aiomysql", "+pymysql")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
