"""Immutable settings for local development."""

import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError


class ConfigError(ValueError):
    """Configuration error without secret values."""


class Settings(BaseModel):
    """Read environment variables in preference to the local .env file."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    data_dir: Path = Path("data")
    device: Literal["cpu", "cuda", "mps"] = "cpu"
    embedding_model: str = Field(default="intfloat/multilingual-e5-small", min_length=1)
    vector_store: Literal["faiss", "chroma"] = "faiss"
    top_k: int = Field(default=5, ge=1, le=100)
    crawl_delay: float = Field(default=4, ge=2, le=3600, allow_inf_nan=False)
    ollama_model: str = "off"
    ollama_url: str = "http://127.0.0.1:11434"
    min_score: float = Field(default=0.78, ge=-1, le=1)
    use_reranker: bool = False
    llm_api_key: SecretStr | None = Field(default=None, repr=False, exclude=True)


def load_settings(path: Path = Path(".env")) -> Settings:
    """Accept unquoted KEY=value lines and full-line comments."""
    values = {}
    lines = path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []
    for n, line in enumerate(lines, 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition("=")
        name = key.strip().lower()
        if not sep or name not in Settings.model_fields or name in values:
            raise ConfigError(f"Invalid or duplicate setting on line {n}")
        if value.strip().startswith(("'", '"')):
            raise ConfigError(f"Use unquoted values on line {n}")
        values[name] = value.strip()
    for name in Settings.model_fields:
        if name.upper() in os.environ:
            values[name] = os.environ[name.upper()].strip()
    if not values.get("llm_api_key"):
        values.pop("llm_api_key", None)
    if "" in values.values():
        raise ConfigError("Empty setting")
    try:
        return Settings.model_validate(values)
    except ValidationError as exc:
        fields = [str(e["loc"][0]).upper() for e in exc.errors()]
        raise ConfigError(f"Invalid settings: {', '.join(fields)}") from None
