"""Step 5b — Market Research Agent (uses BOTH Groq and Gemini + search_tools.py).

Job:
  1. Ask Groq (fast!) to turn the user's question into 2-3 sharp news search queries
  2. Call tools/search_tools.py to fetch articles + download full text for top 3
  3. Build a numbered source packet ([1], [2], ...) keeping URL, date, trust & content type
  4. Ask Gemini (strong reader!) to filter out off-topic articles and answer
     with inline citations [1], exact verbatim quotes, and full proof links!

Test it directly (with debug=True so you can inspect every step):
  python -m agents.research_agent
"""

from __future__ import annotations

from typing import Any

from services.llm import extract_text, get_gemini, get_groq
from tools.search_tools import enrich_articles_with_full_text, search_multiple_queries


def generate_search_queries(
    company: str,
    question: str,
    num_queries: int = 2,
    debug: bool = False,
) -> list[str]:
    """Use Groq (fast!) to write short, focused DuckDuckGo news queries."""
    prompt = f"""Write {num_queries} short, specific news search queries to answer this question about {company}.

Question: {question}

Rules:
- Output ONLY the queries, one per line.
- No numbering, no bullet points, no quotes, no extra text.
- Include the company name in every query.
- Keep each query under 9 words so news search returns sharp matches.
"""
    reply = get_groq().invoke(prompt)
    raw_text = extract_text(reply)

    queries: list[str] = []
    # splitlines() breaks the reply into individual lines safely on Windows/Mac/Linux.
    for line in raw_text.splitlines():
        # Strip accidental bullets/numbers in case the model ignores the formatting rule.
        clean = line.strip().lstrip("-•*0123456789.) ").strip('"').strip("'")
        if clean:
            queries.append(clean)

    # Trim to requested count; if Groq somehow returned empty text, use a safe fallback query.
    queries = queries[:num_queries] or [f"{company} {question}"]

    if debug:
        print(f"\n[debug] --- Groq wrote {len(queries)} search query(ies) ---")
        for i, q in enumerate(queries, start=1):
            print(f"[debug]   Query {i}: {q}")

    return queries


def _build_sources_block(articles: list[dict[str, Any]]) -> str:
    """Format fetched articles into a numbered block Gemini can cite as [1], [2]..."""
    blocks: list[str] = []

    # start=1 so citation numbers match human reading: [1], [2], [3]...
    for idx, art in enumerate(articles, start=1):
        # Use full_text when we extracted it; otherwise fall back to DuckDuckGo's snippet.
        body = art.get("full_text") or art.get("snippet") or "(no text available)"
        blocks.append(
            f"[{idx}] TITLE: {art['title']}\n"
            f"    SOURCE: {art['source']} (domain: {art['domain']})\n"
            f"    DATE: {art['date']}\n"
            f"    RELIABILITY: {art['reliability'].upper()}\n"
            f"    READ_DEPTH: {art['content_type']}\n"
            f"    URL: {art['url']}\n"
            f"    TEXT:\n{body}"
        )

    return "\n\n---\n\n".join(blocks)


def _build_analysis_prompt(
    company: str,
    question: str,
    sources_block: str,
) -> str:
    """Build the grounded prompt that forces proof, quotes, and relevance filtering."""
    return f"""You are the Market Research Agent inside FINVEST AI.

Answer this question about {company} using ONLY the numbered news sources below.

User Question: {question}

STRICT PROOF & RELIABILITY RULES:
1. IGNORE any source that is off-topic or mainly about a different company (do NOT force it into the answer).
2. Check each source's DATE. If a source is noticeably older than the latest news, point that out honestly.
3. Never invent facts, numbers, or dates that are not written inside the sources below.
4. For EVERY key claim:
   - Add its inline citation number, like [1] or [2].
   - Include a short VERBATIM quote (the exact line inside quotes `"..."`) proving the claim!
5. Prefer `HIGH` and `MEDIUM` reliability sources; if a fact comes only from a `LOW` reliability or `snippet`-only source, mention that caveat clearly.
6. If the sources do NOT fully answer the question, state clearly what is still missing (never guess!).

FORMAT YOUR RESPONSE LIKE THIS:
### Key Findings
- Bullet point summarizing a finding [1]
  - Proof quote: "exact sentence copied from source [1]"

### Sources Used
- [1] Title — Source | Date | Reliability | Read depth (full_article/snippet) | URL

(Only list sources you actually cited. Also add one line at the end listing any skipped off-topic sources and why, if any.)

--- NUMBERED SOURCES ---
{sources_block}
"""


def run_research_agent(
    company: str,
    question: str,
    num_queries: int = 2,
    max_results_per_query: int = 4,
    max_full_articles: int = 3,
    debug: bool = False,
) -> dict[str, Any]:
    """Run the full Research Agent: Groq queries -> DuckDuckGo + full text -> Gemini proof summary."""
    # 1. Groq writes sharp news search queries (fast & saves Gemini quota).
    queries = generate_search_queries(
        company=company,
        question=question,
        num_queries=num_queries,
        debug=debug,
    )

    # 2. Fetch unique articles via DuckDuckGo (tools/search_tools.py).
    articles = search_multiple_queries(
        queries=queries,
        max_results_per_query=max_results_per_query,
        debug=debug,
    )

    if not articles:
        return {
            "company": company,
            "question": question,
            "queries_used": queries,
            "articles": [],
            "analysis": f"No news sources were found for {company} regarding: {question}",
        }

    # 3. Download full article text for the top N most trustworthy URLs (keeps snippets too!).
    articles = enrich_articles_with_full_text(
        articles=articles,
        max_articles=max_full_articles,
        debug=debug,
    )

    # 4. Pack everything into numbered citations and let Gemini read, filter & cite.
    sources_block = _build_sources_block(articles)
    prompt = _build_analysis_prompt(company, question, sources_block)

    if debug:
        full_count = sum(1 for a in articles if a["content_type"] == "full_article")
        print(
            f"\n[debug] --- Sending {len(articles)} source(s) "
            f"({full_count} full_article, {len(articles) - full_count} snippet) "
            f"~{len(prompt)} chars to Gemini ---"
        )

    reply = get_gemini().invoke(prompt)
    analysis = extract_text(reply)

    return {
        "company": company,
        "question": question,
        "queries_used": queries,
        "articles": articles,
        "analysis": analysis,
    }


# Only runs when I run this file directly (not when imported by LangGraph later).
if __name__ == "__main__":
    result = run_research_agent(
        company="Microsoft",
        question="Why is Microsoft spending so much on CapEx and AI data centers?",
        num_queries=2,
        max_results_per_query=4,
        max_full_articles=3,
        debug=True,
    )

    print("\n=== RESEARCH AGENT OUTPUT ===")
    print(f"Company: {result['company']}")
    print(f"Queries used: {result['queries_used']}")
    print("\n--- Grounded Gemini Analysis (with quotes & URLs) ---")
    print(result["analysis"])
