"""One way to ask any of the configured models for structured data.

Gemini, Groq and Ollama all accept the same "chat completions" request, so changing provider or
model is only a setting.
"""

import logging
import time
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from app.config import get_settings

log = logging.getLogger(__name__)


class Strict(BaseModel):
    """Every field is required and no others are allowed, which strict JSON modes insist on."""

    model_config = ConfigDict(extra="forbid")


class LlmError(Exception):
    """No model gave a usable answer. The message is shown to users."""


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    model: str
    key: str
    max_chars: int  # how much page text fits in the model or its free-tier limits
    timeout: int = 90
    extra: tuple[tuple[str, Any], ...] = ()


def providers(hard: bool = False) -> list[Provider]:
    s = get_settings()
    found = []
    if s.gemini_api_key:
        base = "https://generativelanguage.googleapis.com/v1beta/openai"
        models = [s.gemini_model, s.gemini_hard_model]
        for model in reversed(models) if hard else models:
            found.append(Provider("gemini", base, model, s.gemini_api_key, 80_000))
    if s.groq_api_key:
        base = "https://api.groq.com/openai/v1"
        found.append(Provider("groq", base, s.groq_model, s.groq_api_key, 18_000))
    if s.ollama_url:
        base = f"{s.ollama_url.rstrip('/')}/v1"
        extra = (("reasoning_effort", "none"),)
        found.append(
            Provider("ollama", base, s.ollama_model, "local", 16_000, s.ollama_timeout, extra)
        )
    return found


def json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic's schema with references written out; not every provider follows "$ref"."""
    schema = model.model_json_schema()
    definitions = schema.pop("$defs", {})

    def expand(node: Any) -> Any:
        if isinstance(node, list):
            return [expand(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return expand(deepcopy(definitions[node["$ref"].rsplit("/", 1)[-1]]))
        # "title" is noise, except where it is the name of a real field.
        return {
            key: {k: expand(v) for k, v in value.items()} if key == "properties" else expand(value)
            for key, value in node.items()
            if not (key == "title" and isinstance(value, str))
        }

    return expand(schema)


def _request(client: httpx.Client, p: Provider, system: str, user: str, schema: dict) -> str:
    body = {
        "model": p.model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "answer", "strict": True, "schema": schema},
        },
        **dict(p.extra),
    }
    for attempt in range(3):
        r = client.post(
            f"{p.base_url}/chat/completions",
            json=body,
            headers={"Authorization": f"Bearer {p.key}"},
            timeout=p.timeout,
        )
        if r.status_code not in {429, 500, 502, 503} or attempt == 2:
            break
        try:
            wait = float(r.headers.get("retry-after", ""))
        except ValueError:
            wait = 5.0 * (attempt + 1)
        if wait > 60:
            break  # a daily limit; let the next provider try
        time.sleep(wait)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"] or ""


def ask[T: BaseModel](
    answer: type[T],
    system: str,
    build_prompt: Callable[[int], str],
    *,
    hard: bool = False,
    client: httpx.Client | None = None,
) -> tuple[T, str]:
    """Return (answer, model name). `build_prompt` gets the number of characters that fit."""
    chain = providers(hard)
    if not chain:
        raise LlmError("No AI service is set up. Add a Gemini or Groq key to the server settings.")
    schema = json_schema(answer)
    with client or httpx.Client() as http:
        for p in chain:
            try:
                raw = _request(http, p, system, build_prompt(p.max_chars), schema)
                return answer.model_validate_json(raw.strip()), p.model
            except (httpx.HTTPError, ValidationError, KeyError, IndexError, ValueError) as exc:
                # Never log the request: its headers hold the key.
                status = getattr(getattr(exc, "response", None), "status_code", "")
                log.warning("%s %s failed: %s %s", p.name, p.model, type(exc).__name__, status)
    raise LlmError("The AI services did not give a usable answer. Try again later.")
