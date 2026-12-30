"""Step 1 — Simple LLM connection helpers (Gemini & Groq).

WHY THIS FILE EXISTS:
Every agent we build later needs to talk to an LLM. Instead of repeating
API key setup and model names inside every file, we put small helper
functions right here:
  - get_gemini()           -> Google Gemini (great for long context & analysis)
  - get_groq()             -> Groq (super fast for quick tasks like routing)
  - extract_text(response) -> turns either model's reply into a plain string

Run this file directly to check that both API keys work:
    python -m services.llm
"""

from typing import Any

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq

from config import settings


def get_gemini() -> ChatGoogleGenerativeAI:
    """Return a ready-to-use Google Gemini chat model.

    Note: `gemini-3.5-flash-lite` uses fixed sampling defaults and ignores
    `temperature`, so we omit it here to avoid a harmless warning.
    """
    if not settings.gemini_api_key or settings.gemini_api_key == "your_gemini_api_key_here":
        raise ValueError("GEMINI_API_KEY is missing in your .env file.")

    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key,
    )


def get_groq(temperature: float = 0.0) -> ChatGroq:
    """Return a ready-to-use Groq chat model.

    temperature=0.0 means steady, repeatable answers (good for finance!).
    Higher values (like 0.7) make answers more random/creative.
    """
    if not settings.groq_api_key or settings.groq_api_key == "your_groq_api_key_here":
        raise ValueError("GROQ_API_KEY is missing in your .env file.")

    return ChatGroq(
        model=settings.groq_model,
        api_key=settings.groq_api_key,
        temperature=temperature,
    )


def extract_text(response: Any) -> str:
    """Convert an LLM reply into clean plain text.

    Why needed: Groq returns `response.content` as a plain string, while
    Gemini returns a list of dict blocks like:
        [{'type': 'text', 'text': 'Hello!'}, {'type': 'text', 'text': ' ...'}]
    This helper handles BOTH formats cleanly so later agents don't break.
    """
    content = getattr(response, "content", response)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in content
        ]
        return "".join(parts)
    return str(content)


# This block only runs when you execute: `python -m services.llm`
# It does NOT run when another file imports `get_gemini` or `get_groq`.
if __name__ == "__main__":
    prompt = "Say hello and tell me one fun fact about finance in one short sentence."

    print("Testing Gemini...")
    gemini_reply = get_gemini().invoke(prompt)
    print("Gemini:", extract_text(gemini_reply))

    print("\nTesting Groq...")
    groq_reply = get_groq().invoke(prompt)
    print("Groq:", extract_text(groq_reply))
