"""Provider adapters.

Each provider exposes a common interface:

    provider = get_provider(model_cfg)
    text = provider.generate(system_prompt, user_prompt)

All network providers use only the ``requests`` library against the documented
REST APIs (no vendor SDKs, to keep dependencies minimal). The Mock provider
performs no network call and deterministically fabricates a plausible short
Hebrew draft by echoing key phrases from the prompt. It is meant for offline
testing/demos and CI only, never for real evaluation.
"""

from __future__ import annotations

import os
import re

import requests

DEFAULT_TIMEOUT = 60


class MissingAPIKeyError(Exception):
    """Raised when a non-mock provider has no API key configured."""


class ProviderError(Exception):
    """Raised for unknown providers or malformed provider responses."""


class BaseProvider:
    provider_name = "base"

    def __init__(self, model_cfg: dict):
        self.model_cfg = model_cfg
        self.model = model_cfg.get("model")
        self.base_url = model_cfg.get("base_url")

    def _require_key(self) -> str:
        env = self.model_cfg.get("api_key_env")
        if not env:
            raise MissingAPIKeyError(
                f"Provider '{self.provider_name}' has no api_key_env configured"
            )
        key = (os.environ.get(env) or "").strip()
        if not key:
            raise MissingAPIKeyError(
                f"Environment variable {env} is not set or empty "
                f"(required for model id using provider '{self.provider_name}')"
            )
        return key

    def generate(self, system_prompt: str, user_prompt: str) -> str:  # pragma: no cover
        raise NotImplementedError


class OpenAIProvider(BaseProvider):
    provider_name = "openai"

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        key = self._require_key()
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }
        resp = requests.post(
            self.base_url, json=payload, headers=headers, timeout=DEFAULT_TIMEOUT
        )
        resp.raise_for_status()
        data = resp.json()
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"Unexpected OpenAI response shape: {data}") from exc


class PerplexityProvider(OpenAIProvider):
    """Perplexity exposes an OpenAI-compatible chat completions endpoint."""

    provider_name = "perplexity"


class AnthropicProvider(BaseProvider):
    provider_name = "anthropic"

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        key = self._require_key()
        payload = {
            "model": self.model,
            "max_tokens": 1024,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        headers = {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        resp = requests.post(
            self.base_url, json=payload, headers=headers, timeout=DEFAULT_TIMEOUT
        )
        resp.raise_for_status()
        data = resp.json()
        try:
            return data["content"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"Unexpected Anthropic response shape: {data}") from exc


class GeminiProvider(BaseProvider):
    provider_name = "gemini"

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        key = self._require_key()
        url = f"{self.base_url}/{self.model}:generateContent?key={key}"
        combined = f"{system_prompt}\n\n{user_prompt}"
        payload = {"contents": [{"parts": [{"text": combined}]}]}
        headers = {"Content-Type": "application/json"}
        resp = requests.post(url, json=payload, headers=headers, timeout=DEFAULT_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"Unexpected Gemini response shape: {data}") from exc


class MockProvider(BaseProvider):
    """Deterministic, offline provider used for tests, CI, and demo runs."""

    provider_name = "mock"

    def _require_key(self) -> str | None:  # no key needed
        return None

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        return build_mock_draft(system_prompt, user_prompt)


PROVIDERS = {
    "openai": OpenAIProvider,
    "perplexity": PerplexityProvider,
    "anthropic": AnthropicProvider,
    "gemini": GeminiProvider,
    "mock": MockProvider,
}


def get_provider(model_cfg: dict) -> BaseProvider:
    provider = model_cfg.get("provider")
    cls = PROVIDERS.get(provider)
    if cls is None:
        raise ProviderError(
            f"Unknown provider '{provider}'. Known: {sorted(PROVIDERS)}"
        )
    return cls(model_cfg)


# --------------------------------------------------------------------------- #
# Mock draft generation
# --------------------------------------------------------------------------- #

_HEBREW_RE = re.compile(r"[֐-׿]")


def _hebrew_segments(text: str) -> list[str]:
    """Split text into short segments that contain Hebrew, cleaned of markup."""
    segments = re.split(r"[\n\.\!\?]+", text or "")
    out = []
    for seg in segments:
        seg = seg.strip(" \t-*#•").strip()
        if len(seg) >= 4 and _HEBREW_RE.search(seg):
            out.append(seg)
    return out


def build_mock_draft(system_prompt: str, user_prompt: str) -> str:
    """Fabricate a deterministic Hebrew draft by echoing prompt phrases.

    The richness of the output scales with the richness of the *system* prompt:
    a thin v1 system prompt yields a thin draft, while a detailed v2 prompt
    (brand voice, ethics, format rules) yields a fuller draft. This lets the
    heuristic judge surface a measurable v1-vs-v2 quality difference offline.
    """
    sys_segments = _hebrew_segments(system_prompt)
    brief_segments = _hebrew_segments(user_prompt)

    lines = [
        "טיוטה (MOCK) — נוצרה ללא קריאה למודל אמיתי, לצורכי בדיקה והדגמה בלבד.",
        "",
    ]
    if brief_segments:
        lines.append(brief_segments[0] + ".")
        lines.append("")

    lines.append("על בסיס הבריף:")
    for seg in brief_segments:
        lines.append(f"- {seg}.")

    if sys_segments:
        lines.append("")
        lines.append("בהתאם להנחיות ולקול המותג:")
        for seg in sys_segments:
            lines.append(f"- {seg}.")

    lines.append("")
    lines.append(
        "לבדיקת התאמה ראשונית ולפרטים נוספים ניתן ליצור קשר במהירות ב-WhatsApp "
        "או בטלפון, ונחזור אליכם בהקדם."
    )
    return "\n".join(lines)
