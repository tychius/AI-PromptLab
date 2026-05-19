from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


if not os.getenv("PROMPTLAB_SKIP_DOTENV"):
    for env_path in [Path(__file__).resolve().parents[3] / ".env", Path.cwd() / ".env"]:
        if env_path.exists():
            load_dotenv(env_path, override=True)
            break


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("PROMPTLAB_DATABASE_URL", "sqlite:///./data/promptlab.db")
    artifact_dir: Path = Path(os.getenv("PROMPTLAB_ARTIFACT_DIR", "./data/artifacts"))
    export_dir: Path = Path(os.getenv("PROMPTLAB_EXPORT_DIR", "./data/exports"))
    default_budget_usd: float = float(os.getenv("PROMPTLAB_DEFAULT_BUDGET_USD", "5.00"))
    host_warning: str = os.getenv("PROMPTLAB_HOST_WARNING", "Bind to 127.0.0.1 for local-only use.")
    provider_timeout_seconds: float = float(os.getenv("PROMPTLAB_PROVIDER_TIMEOUT_SECONDS", "120"))
    allow_live_provider_calls: bool = os.getenv("PROMPTLAB_ALLOW_LIVE_PROVIDER_CALLS", "false").lower() in {"1", "true", "yes"}

    @property
    def provider_key_status(self) -> dict[str, bool]:
        return {
            "openai": bool(os.getenv("OPENAI_API_KEY")),
            "google": bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")),
            "anthropic": bool(os.getenv("ANTHROPIC_API_KEY")),
            "xai": bool(os.getenv("XAI_API_KEY")),
            "ollama": bool(os.getenv("OLLAMA_BASE_URL")),
        }

    def provider_api_key(self, adapter_type: str) -> str | None:
        keys = {
            "openai": os.getenv("OPENAI_API_KEY"),
            "google": os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"),
            "anthropic": os.getenv("ANTHROPIC_API_KEY"),
            "xai": os.getenv("XAI_API_KEY"),
        }
        return keys.get(adapter_type)


settings = Settings()
