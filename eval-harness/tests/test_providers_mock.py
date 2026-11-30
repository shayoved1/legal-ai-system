import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import providers


def test_mock_provider_no_key_needed_and_echoes_hebrew():
    cfg = {"provider": "mock", "model": "mock-echo", "api_key_env": None}
    provider = providers.get_provider(cfg)
    out = provider.generate("קול מותג אסטרטגי", "כתוב מאמר על פירוק שיתוף")
    assert "פירוק שיתוף" in out
    assert "WhatsApp" in out  # mock always includes a CTA line


def test_mock_is_deterministic():
    cfg = {"provider": "mock", "model": "mock-echo", "api_key_env": None}
    p = providers.get_provider(cfg)
    assert p.generate("sys", "משהו בעברית") == p.generate("sys", "משהו בעברית")


def test_richer_system_prompt_yields_longer_draft():
    cfg = {"provider": "mock", "model": "mock-echo", "api_key_env": None}
    p = providers.get_provider(cfg)
    thin = p.generate("You are a writer.", "כתוב תוכן בעברית")
    rich = p.generate(
        "אתה כותב בעברית. קול ישיר ואסטרטגי. סיים בקריאה לפעולה ב-WhatsApp. עמוד באתיקה.",
        "כתוב תוכן בעברית",
    )
    assert len(rich) > len(thin)


def test_missing_api_key_raises():
    cfg = {
        "provider": "openai",
        "model": "gpt-4o",
        "api_key_env": "OPENAI_API_KEY",
        "base_url": "https://example.invalid",
    }
    provider = providers.get_provider(cfg)
    old = os.environ.pop("OPENAI_API_KEY", None)
    try:
        with pytest.raises(providers.MissingAPIKeyError):
            provider.generate("s", "u")
    finally:
        if old is not None:
            os.environ["OPENAI_API_KEY"] = old


def test_unknown_provider_raises():
    with pytest.raises(providers.ProviderError):
        providers.get_provider({"provider": "does-not-exist"})
