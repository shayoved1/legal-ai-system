"""
LegalAgent – Central configuration.

All settings are loaded from environment variables (via .env file)
with sensible defaults. Import `cfg` anywhere in the project.
"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=True)
except ImportError:
    pass  # python-dotenv is optional; user can set env vars directly


class Config:
    """Singleton-ish configuration object."""

    # -- Paths ---------------------------------------------------------------
    BASE_DIR = Path(os.environ.get(
        "LEGAL_DIR",
        Path(__file__).resolve().parent.parent,  # …/LegalAgent
    ))
    PDF_DIR = BASE_DIR / "pdfs"
    OUTPUT_DIR = BASE_DIR / "output"
    CHROMA_DIR = BASE_DIR / "vectordb"

    # -- LLM -----------------------------------------------------------------
    OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
    OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o")
    OPENAI_EMBEDDING_MODEL = os.environ.get("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")

    ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
    ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")

    # Which provider to use by default: "openai" | "anthropic"
    LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "openai")

    # -- Analysis parameters --------------------------------------------------
    MAX_TEXT_FOR_LLM = int(os.environ.get("MAX_TEXT_FOR_LLM", 24000))
    CHUNK_SIZE = int(os.environ.get("CHUNK_SIZE", 1000))
    CHUNK_OVERLAP = int(os.environ.get("CHUNK_OVERLAP", 200))
    TOP_K_RESULTS = int(os.environ.get("TOP_K_RESULTS", 5))

    # -- OCR ------------------------------------------------------------------
    TESSERACT_LANG = os.environ.get("TESSERACT_LANG", "heb+eng")
    OCR_DPI = int(os.environ.get("OCR_DPI", 300))

    # -- Web UI ---------------------------------------------------------------
    STREAMLIT_PORT = int(os.environ.get("STREAMLIT_PORT", 8501))
    APP_PASSWORD = os.environ.get("APP_PASSWORD", "")

    def __init__(self):
        # Ensure directories exist
        self.PDF_DIR.mkdir(parents=True, exist_ok=True)
        self.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        self.CHROMA_DIR.mkdir(parents=True, exist_ok=True)

    @property
    def has_openai(self) -> bool:
        return bool(self.OPENAI_API_KEY)

    @property
    def has_anthropic(self) -> bool:
        return bool(self.ANTHROPIC_API_KEY)

    @property
    def has_any_llm(self) -> bool:
        return self.has_openai or self.has_anthropic

    def get_active_provider(self) -> str:
        """Return the provider to use, falling back if needed."""
        if self.LLM_PROVIDER == "openai" and self.has_openai:
            return "openai"
        if self.LLM_PROVIDER == "anthropic" and self.has_anthropic:
            return "anthropic"
        # Fallback
        if self.has_openai:
            return "openai"
        if self.has_anthropic:
            return "anthropic"
        return "none"

    def status_report(self) -> dict:
        """Return a dict describing current config state."""
        return {
            "base_dir": str(self.BASE_DIR),
            "llm_provider": self.get_active_provider(),
            "openai_key_set": self.has_openai,
            "anthropic_key_set": self.has_anthropic,
            "openai_model": self.OPENAI_MODEL,
            "anthropic_model": self.ANTHROPIC_MODEL,
            "embedding_model": self.OPENAI_EMBEDDING_MODEL,
            "chunk_size": self.CHUNK_SIZE,
            "top_k": self.TOP_K_RESULTS,
        }


cfg = Config()
