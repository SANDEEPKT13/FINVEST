"""Centralized configuration for FINVEST AI.

WHY THIS FILE EXISTS:
Instead of scattering `os.getenv(...)`, magic numbers (like `max_retries = 2`),
and folder paths across 20 files, we keep them in ONE place. That makes it:
  1. Easy to see every knob that controls the system.
  2. Easy to override settings in tests without touching code.
  3. Impossible to forget an API key or budget guardrail.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Resolve project root dynamically (works on Windows, macOS, and Linux).
PROJECT_ROOT = Path(__file__).resolve().parent

# Load variables from `.env` into `os.environ` (no error if `.env` doesn't exist yet).
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    """Immutable application settings loaded from environment variables.

    `frozen=True` prevents any agent or node from accidentally mutating
    global configuration at runtime.
    """

    # --- LLM provider routing ---
    # Using two roles ("default" vs "fast") lets us send heavy reasoning tasks
    # to Gemini (huge context) and tiny routing tasks to Groq (very low latency).
    llm_default_provider: str = field(
        default_factory=lambda: os.getenv("LLM_DEFAULT_PROVIDER", "gemini").lower()
    )
    llm_fast_provider: str = field(
        default_factory=lambda: os.getenv("LLM_FAST_PROVIDER", "groq").lower()
    )

    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(
        default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    )

    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", ""))
    groq_model: str = field(
        default_factory=lambda: os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    )

    # --- External data sources ---
    sec_user_agent: str = field(
        default_factory=lambda: os.getenv(
            "SEC_USER_AGENT", "FINVEST-AI-LearningProject contact@example.com"
        )
    )
    tavily_api_key: str = field(default_factory=lambda: os.getenv("TAVILY_API_KEY", ""))

    # --- Reliability & loop budgets ---
    # In agentic workflows, ALWAYS bound retries and token spend so a bad query
    # or flaky API can never create an infinite loop.
    max_research_iterations: int = field(
        default_factory=lambda: int(os.getenv("MAX_RESEARCH_ITERATIONS", "2"))
    )
    max_tool_calls_per_agent: int = field(
        default_factory=lambda: int(os.getenv("MAX_TOOL_CALLS_PER_AGENT", "6"))
    )
    max_total_tokens_budget: int = field(
        default_factory=lambda: int(os.getenv("MAX_TOTAL_TOKENS_BUDGET", "150000"))
    )

    # --- Local filesystem paths ---
    data_dir: Path = PROJECT_ROOT / "data"
    raw_filings_dir: Path = PROJECT_ROOT / "data" / "raw_filings"
    vectorstore_dir: Path = PROJECT_ROOT / "data" / "vectorstore"
    traces_dir: Path = PROJECT_ROOT / "data" / "traces"

    def ensure_directories(self) -> None:
        """Create local runtime folders if they do not exist yet."""
        for directory in (
            self.data_dir,
            self.raw_filings_dir,
            self.vectorstore_dir,
            self.traces_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


# Singleton instance imported across the project: `from config import settings`
settings = Settings()
