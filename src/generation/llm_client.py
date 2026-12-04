"""Client LLM compatible OpenAI (Ollama, Groq, OpenAI, etc.)."""

from __future__ import annotations

import copy
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import yaml

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "llm_config.yaml"


@dataclass(frozen=True, slots=True)
class LLMConfig:
    base_url: str
    model: str
    small_model: str
    temperature: float = 0.0
    max_tokens: int = 1200
    timeout_s: int = 60
    api_key_env: str = "LLM_API_KEY"


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        current = result.get(key)
        if isinstance(value, dict) and isinstance(current, dict):
            result[key] = _deep_merge(current, value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_llm_config(
    env: str | None = None,
    path: str | Path | None = None,
) -> LLMConfig:
    """Charge `config/llm_config.yaml` pour le profil demandé."""
    config_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"Configuration invalide : {config_path}")

    profile = (env or os.getenv("APP_ENV") or "local").strip().lower()
    defaults = raw.get("defaults") or {}
    profiles = raw.get("profiles") or {}
    if profile not in profiles:
        raise ValueError(f"Profil '{profile}' absent de {config_path}")
    merged = _deep_merge(defaults, profiles[profile])

    return LLMConfig(
        base_url=str(merged.get("base_url", "http://localhost:11434/v1")),
        model=str(merged.get("model", "llama3.1:8b")),
        small_model=str(merged.get("small_model", merged.get("model", "llama3.1:8b"))),
        temperature=float(merged.get("temperature", 0)),
        max_tokens=int(merged.get("max_tokens", 1200)),
        timeout_s=int(merged.get("timeout_s", 60)),
        api_key_env=str(merged.get("api_key_env", "LLM_API_KEY")),
    )


class LLMClient:
    def __init__(self, config: LLMConfig | None = None, *, api_key: str | None = None) -> None:
        self._config = config or load_llm_config()
        self._api_key = api_key if api_key is not None else os.getenv(self._config.api_key_env, "")

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
    ) -> str:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        payload = {
            "model": model or self._config.model,
            "messages": messages,
            "temperature": self._config.temperature if temperature is None else temperature,
            "max_tokens": self._config.max_tokens,
        }
        url = f"{self._config.base_url.rstrip('/')}/chat/completions"
        with httpx.Client(timeout=self._config.timeout_s) as client:
            response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
        return str(data["choices"][0]["message"]["content"])
