from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./bankgpt.db"
    redis_url: str = ""
    llm_provider: str = "auto"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-fable-5"
    llm_model: str = ""
    execution_mode: str = "auto"
    max_retries: int = 3
    retry_base_delay: float = 0.4
    approval_timeout_minutes: int = 30
    risk_level_bounds: str = "20,45,75"
    audit_anchor_path: str = "./audit_anchors.jsonl"
    audit_anchor_interval: int = 25
    idempotency_window_seconds: int = 10
    demo_user_id: str = "user-001"
    portal_base_url: str = "http://localhost:8000"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    def resolve_provider(self) -> str:
        if self.llm_provider in ("groq", "anthropic", "rules"):
            return self.llm_provider
        if self.groq_api_key:
            return "groq"
        if self.anthropic_api_key:
            return "anthropic"
        return "rules"


settings = Settings()
