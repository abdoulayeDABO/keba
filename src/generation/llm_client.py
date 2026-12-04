"""Client LLM compatible OpenAI (Ollama, Groq, OpenAI, etc.)."""

from __future__ import annotations

import copy
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

import httpx
import yaml

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "llm_config.yaml"


@dataclass(frozen=True, slots=True)
class LLMProvider:
    base_url: str
    model: str
    api_key_env: str = "LLM_API_KEY"


@dataclass(frozen=True, slots=True)
class LLMConfig:
    base_url: str
    model: str
    small_model: str
    temperature: float = 0.0
    max_tokens: int = 1200
    timeout_s: int = 60
    api_key_env: str = "LLM_API_KEY"
    fallback: tuple[LLMProvider, ...] = ()


class LLMError(RuntimeError):
    """Aucun fournisseur LLM n'a pu répondre."""


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        current = result.get(key)
        if isinstance(value, dict) and isinstance(current, dict):
            result[key] = _deep_merge(current, value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _parse_fallback(raw: Any) -> tuple[LLMProvider, ...]:
    if not isinstance(raw, list):
        return ()
    providers: list[LLMProvider] = []
    for item in raw:
        if not isinstance(item, dict) or not item.get("base_url") or not item.get("model"):
            continue
        providers.append(
            LLMProvider(
                base_url=str(item["base_url"]),
                model=str(item["model"]),
                api_key_env=str(item.get("api_key_env", "LLM_API_KEY")),
            )
        )
    return tuple(providers)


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
        fallback=_parse_fallback(merged.get("fallback")),
    )


class LLMClient:
    def __init__(
        self,
        config: LLMConfig | None = None,
        *,
        api_key: str | None = None,
        http_client_factory: Any | None = None,
    ) -> None:
        self._config = config or load_llm_config()
        self._api_key = api_key if api_key is not None else os.getenv(
            self._config.api_key_env, ""
        )
        self._http_client_factory = http_client_factory or httpx.Client

    def _providers(self) -> list[LLMProvider]:
        primary = LLMProvider(
            base_url=self._config.base_url,
            model=self._config.model,
            api_key_env=self._config.api_key_env,
        )
        return [primary, *self._config.fallback]

    def _api_key_for(self, provider: LLMProvider, *, primary: bool) -> str:
        if primary and self._api_key:
            return self._api_key
        return os.getenv(provider.api_key_env, "")

    @staticmethod
    def _headers(api_key: str) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        return headers

    def _payload(
        self,
        messages: list[dict[str, str]],
        *,
        model: str,
        temperature: float | None,
        stream: bool,
    ) -> dict[str, Any]:
        return {
            "model": model,
            "messages": messages,
            "temperature": self._config.temperature
            if temperature is None
            else temperature,
            "max_tokens": self._config.max_tokens,
            "stream": stream,
        }

    def _complete_provider(
        self,
        provider: LLMProvider,
        messages: list[dict[str, str]],
        *,
        model: str,
        temperature: float | None,
        api_key: str,
    ) -> str:
        url = f"{provider.base_url.rstrip('/')}/chat/completions"
        with self._http_client_factory(timeout=self._config.timeout_s) as client:
            response = client.post(
                url,
                headers=self._headers(api_key),
                json=self._payload(
                    messages,
                    model=model,
                    temperature=temperature,
                    stream=False,
                ),
            )
            response.raise_for_status()
            data = response.json()
        return str(data["choices"][0]["message"]["content"])

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
    ) -> str:
        errors: list[str] = []
        for index, provider in enumerate(self._providers()):
            try:
                return self._complete_provider(
                    provider,
                    messages,
                    model=model or provider.model,
                    temperature=temperature,
                    api_key=self._api_key_for(provider, primary=index == 0),
                )
            except Exception as exc:
                errors.append(f"{provider.model}: {exc}")
        raise LLMError("Aucun fournisseur LLM disponible : " + "; ".join(errors))

    def _stream_provider(
        self,
        provider: LLMProvider,
        messages: list[dict[str, str]],
        *,
        model: str,
        temperature: float | None,
        api_key: str,
    ) -> Iterator[str]:
        url = f"{provider.base_url.rstrip('/')}/chat/completions"
        with self._http_client_factory(timeout=self._config.timeout_s) as client:
            with client.stream(
                "POST",
                url,
                headers=self._headers(api_key),
                json=self._payload(
                    messages,
                    model=model,
                    temperature=temperature,
                    stream=True,
                ),
            ) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line:
                        continue
                    if line.startswith("data:"):
                        line = line[5:].strip()
                    if line == "[DONE]":
                        break
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    choices = data.get("choices") or []
                    if not choices:
                        continue
                    content = (choices[0].get("delta") or {}).get("content")
                    if content:
                        yield str(content)

    def stream(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
    ) -> Iterator[str]:
        errors: list[str] = []
        for index, provider in enumerate(self._providers()):
            emitted = False
            try:
                for chunk in self._stream_provider(
                    provider,
                    messages,
                    model=model or provider.model,
                    temperature=temperature,
                    api_key=self._api_key_for(provider, primary=index == 0),
                ):
                    emitted = True
                    yield chunk
                return
            except Exception as exc:
                errors.append(f"{provider.model}: {exc}")
                if emitted:
                    raise LLMError(
                        "Flux LLM interrompu : " + "; ".join(errors)
                    ) from exc
        raise LLMError("Aucun fournisseur LLM disponible : " + "; ".join(errors))
