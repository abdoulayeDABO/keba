"""Client LLM compatible OpenAI (Ollama, Groq, OpenAI, etc.)."""

from __future__ import annotations

import copy
import json
import os
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import yaml

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "llm_config.yaml"


@dataclass(frozen=True, slots=True)
class LLMProvider:
    """Description d'un fournisseur LLM de secours."""

    base_url: str
    model: str
    api_key_env: str = "LLM_API_KEY"


@dataclass(frozen=True, slots=True)
class LLMConfig:
    """Configuration d'un client LLM, avec fournisseurs de secours optionnels."""

    base_url: str
    model: str
    small_model: str
    temperature: float = 0.0
    max_tokens: int = 1200
    timeout_s: int = 60
    max_retries: int = 3
    api_key_env: str = "LLM_API_KEY"
    fallback: tuple[LLMProvider, ...] = ()


class LLMError(RuntimeError):
    """Aucun fournisseur LLM n'a pu répondre."""


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Fusionne récursivement deux dictionnaires sans muter les entrées."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        current = result.get(key)
        if isinstance(value, dict) and isinstance(current, dict):
            result[key] = _deep_merge(current, value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _parse_fallback(raw: Any) -> tuple[LLMProvider, ...]:
    """Convertit la section de secours de la configuration en fournisseurs valides."""
    if not isinstance(raw, list):
        return ()
    providers: list[LLMProvider] = []
    for item in raw:
        if (
            not isinstance(item, dict)
            or not item.get("base_url")
            or not item.get("model")
        ):
            continue
        providers.append(
            LLMProvider(
                base_url=str(item["base_url"]),
                model=str(item["model"]),
                api_key_env=str(item.get("api_key_env", "LLM_API_KEY")),
            )
        )
    return tuple(providers)


def _env_str(name: str) -> str | None:
    """Retourne une variable d'environnement nettoyée, ou None si absente/vide."""
    value = os.getenv(name)
    if value is None:
        return None
    value = value.strip()
    return value or None


def _env_float(name: str, default: float) -> float:
    """Lit un flottant depuis l'environnement, avec repli sur la valeur par défaut."""
    raw = _env_str(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    """Lit un entier depuis l'environnement, avec repli sur la valeur par défaut."""
    raw = _env_str(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def load_llm_config(
    env: str | None = None,
    path: str | Path | None = None,
) -> LLMConfig:
    """Charge `config/llm_config.yaml` pour le profil demandé.

    Le profil (`test` ou `prod`) fixe les valeurs par défaut ; les variables
    d'environnement `LLM_*` permettent de changer de fournisseur en production
    (auto-hébergé, cloud ou mix) sans toucher au fichier.
    """
    config_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"Configuration invalide : {config_path}")  # noqa: TRY004

    profile = (env or os.getenv("APP_ENV") or "test").strip().lower()
    defaults = raw.get("defaults") or {}
    profiles = raw.get("profiles") or {}
    if profile not in profiles:
        raise ValueError(f"Profil '{profile}' absent de {config_path}")
    merged = _deep_merge(defaults, profiles[profile])

    model = _env_str("LLM_MODEL") or str(merged.get("model", "llama3.1:8b"))
    small_model = _env_str("LLM_SMALL_MODEL") or str(merged.get("small_model", model))

    return LLMConfig(
        base_url=_env_str("LLM_BASE_URL")
        or str(merged.get("base_url", "http://localhost:11434/v1")),
        model=model,
        small_model=small_model,
        temperature=_env_float("LLM_TEMPERATURE", float(merged.get("temperature", 0))),
        max_tokens=_env_int("LLM_MAX_TOKENS", int(merged.get("max_tokens", 1200))),
        timeout_s=_env_int("LLM_TIMEOUT_S", int(merged.get("timeout_s", 60))),
        max_retries=int(merged.get("max_retries", 3)),
        api_key_env=_env_str("LLM_API_KEY_ENV")
        or str(merged.get("api_key_env", "LLM_API_KEY")),
        fallback=_parse_fallback(merged.get("fallback")),
    )


class LLMClient:
    """Client minimal d'API LLM compatible OpenAI avec bascule de fournisseur."""

    def __init__(
        self,
        config: LLMConfig | None = None,
        *,
        api_key: str | None = None,
        http_client_factory: Any | None = None,
    ) -> None:
        """Initialise le client avec une configuration et une clé d'API optionnelles."""
        self._config = config or load_llm_config()
        self._api_key = (
            api_key if api_key is not None else os.getenv(self._config.api_key_env, "")
        )
        self._http_client_factory = http_client_factory or httpx.Client

    @property
    def small_model(self) -> str:
        """Retourne le modèle léger configuré pour les tâches auxiliaires."""
        return self._config.small_model

    def _providers(self) -> list[LLMProvider]:
        """Retourne le fournisseur principal suivi des fournisseurs de secours."""
        primary = LLMProvider(
            base_url=self._config.base_url,
            model=self._config.model,
            api_key_env=self._config.api_key_env,
        )
        return [primary, *self._config.fallback]

    def _api_key_for(self, provider: LLMProvider, *, primary: bool) -> str:
        """Retourne la clé d'API à utiliser pour un fournisseur donné."""
        if primary and self._api_key:
            return self._api_key
        return os.getenv(provider.api_key_env, "")

    @staticmethod
    def _headers(api_key: str) -> dict[str, str]:
        """Construit les en-têtes HTTP, en ajoutant l'authentification si une clé existe."""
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
        """Construit le corps JSON d'une requête chat/completions."""
        return {
            "model": model,
            "messages": messages,
            "temperature": self._config.temperature
            if temperature is None
            else temperature,
            "max_tokens": self._config.max_tokens,
            "stream": stream,
        }

    @staticmethod
    def _is_retryable(exc: Exception) -> bool:
        """Indique si une erreur HTTP transitoire justifie une nouvelle tentative."""
        if isinstance(exc, httpx.TransportError):
            return True
        if isinstance(exc, httpx.HTTPStatusError):
            return exc.response.status_code == 429 or exc.response.status_code >= 500
        return False

    def _retry_delay(self, exc: Exception, attempt: int) -> float:
        """Calcule le délai avant nouvelle tentative."""
        if isinstance(exc, httpx.HTTPStatusError):
            retry_after = exc.response.headers.get("Retry-After")
            if retry_after:
                try:
                    return max(0.0, float(retry_after))
                except ValueError:
                    pass
        return min(60.0, 5.0 * (2**attempt))

    def _complete_provider(
        self,
        provider: LLMProvider,
        messages: list[dict[str, str]],
        *,
        model: str,
        temperature: float | None,
        api_key: str,
    ) -> str:
        """Envoie une requête non streamée à un fournisseur et retourne sa réponse."""
        url = f"{provider.base_url.rstrip('/')}/chat/completions"
        attempts = self._config.max_retries + 1
        for attempt in range(attempts):
            try:
                with self._http_client_factory(
                    timeout=self._config.timeout_s
                ) as client:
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
            except Exception as exc:
                if not self._is_retryable(exc) or attempt == attempts - 1:
                    raise
                time.sleep(self._retry_delay(exc, attempt))
        raise LLMError(f"Échec de la requête LLM après {attempts} tentatives.")

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
    ) -> str:
        """Retourne la réponse complète du premier fournisseur disponible."""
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
            except Exception as exc:  # noqa: BLE001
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
        """Émet les fragments de réponse d'un fournisseur en mode streaming."""
        url = f"{provider.base_url.rstrip('/')}/chat/completions"
        attempts = self._config.max_retries + 1
        for attempt in range(attempts):
            emitted = False
            try:
                with (
                    self._http_client_factory(timeout=self._config.timeout_s) as client,
                    client.stream(
                        "POST",
                        url,
                        headers=self._headers(api_key),
                        json=self._payload(
                            messages,
                            model=model,
                            temperature=temperature,
                            stream=True,
                        ),
                    ) as response,
                ):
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
                            emitted = True
                            yield str(content)
                return
            except Exception as exc:
                if emitted or not self._is_retryable(exc) or attempt == attempts - 1:
                    raise
                time.sleep(self._retry_delay(exc, attempt))

    def stream(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
    ) -> Iterator[str]:
        """Diffuse la réponse du premier fournisseur disponible en streaming."""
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
