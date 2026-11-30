"""Content quality eval harness for the legal-ai-system project.

A small, dependency-light toolkit that runs prompts across multiple LLM
providers on real legal/SEO/service-inquiry scenarios, scores the outputs with
an LLM-as-judge rubric (with a no-key heuristic mock mode), and writes
comparable, versioned leaderboards.
"""

__all__ = ["providers", "judge", "scoring", "runner", "report"]
