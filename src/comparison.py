"""
Comparison & Similarity Engine for Legal Documents.

Provides:
  - Structural comparison between two documents
  - Citation overlap analysis
  - Argument similarity (via vector store)
  - Precedent chain building
  - Side-by-side diff generation
"""
from __future__ import annotations

import re
import logging
from dataclasses import dataclass, field
from collections import Counter
from typing import Optional

logger = logging.getLogger("LegalAgent.Comparison")


# ===================================================================
#  DATA CLASSES
# ===================================================================

@dataclass
class ComparisonResult:
    """Result of comparing two legal documents."""
    file_a: str
    file_b: str
    text_similarity: float  # 0-1 overall Jaccard text similarity
    citation_overlap: CitationOverlap = None
    shared_terms: list[str] = field(default_factory=list)
    structural_diff: dict = field(default_factory=dict)
    summary: str = ""

    def to_dict(self) -> dict:
        return {
            "file_a": self.file_a,
            "file_b": self.file_b,
            "text_similarity": round(self.text_similarity, 4),
            "citation_overlap": self.citation_overlap.to_dict() if self.citation_overlap else None,
            "shared_terms_count": len(self.shared_terms),
            "shared_terms": self.shared_terms[:20],
            "structural_diff": self.structural_diff,
            "summary": self.summary,
        }


@dataclass
class CitationOverlap:
    """Citation overlap between two documents."""
    shared_cases: list[str] = field(default_factory=list)
    shared_statutes: list[str] = field(default_factory=list)
    only_in_a: list[str] = field(default_factory=list)
    only_in_b: list[str] = field(default_factory=list)
    overlap_ratio: float = 0.0

    def to_dict(self) -> dict:
        return {
            "shared_cases": self.shared_cases,
            "shared_statutes": self.shared_statutes,
            "only_in_a_count": len(self.only_in_a),
            "only_in_b_count": len(self.only_in_b),
            "only_in_a": self.only_in_a[:10],
            "only_in_b": self.only_in_b[:10],
            "overlap_ratio": round(self.overlap_ratio, 4),
        }


@dataclass
class PrecedentNode:
    """A single node in a precedent chain."""
    citation: str
    cited_by: list[str] = field(default_factory=list)
    cites: list[str] = field(default_factory=list)
    document_sources: list[str] = field(default_factory=list)


@dataclass
class PrecedentChain:
    """A chain of legal precedents across documents."""
    nodes: dict[str, PrecedentNode] = field(default_factory=dict)

    @property
    def most_cited(self) -> list[tuple[str, int]]:
        """Return citations sorted by how many documents cite them."""
        counts = [(cite, len(node.cited_by)) for cite, node in self.nodes.items()]
        counts.sort(key=lambda x: x[1], reverse=True)
        return counts

    def to_dict(self) -> dict:
        return {
            "total_unique_citations": len(self.nodes),
            "most_cited": [
                {"citation": c, "count": n} for c, n in self.most_cited[:15]
            ],
            "nodes": {
                k: {
                    "cited_by": v.cited_by,
                    "cites": v.cites,
                    "sources": v.document_sources,
                }
                for k, v in list(self.nodes.items())[:30]
            },
        }


# ===================================================================
#  TEXT SIMILARITY
# ===================================================================

def _tokenize(text: str) -> list[str]:
    """Simple word tokenization."""
    return re.findall(r"[\w\u0590-\u05FF]+", text)


def jaccard_similarity(text_a: str, text_b: str) -> float:
    """Compute Jaccard similarity between two texts."""
    tokens_a = set(_tokenize(text_a))
    tokens_b = set(_tokenize(text_b))

    if not tokens_a and not tokens_b:
        return 1.0
    if not tokens_a or not tokens_b:
        return 0.0

    intersection = tokens_a & tokens_b
    union = tokens_a | tokens_b
    return len(intersection) / len(union)


def cosine_similarity_bow(text_a: str, text_b: str) -> float:
    """Bag-of-words cosine similarity."""
    tokens_a = Counter(_tokenize(text_a))
    tokens_b = Counter(_tokenize(text_b))

    common = set(tokens_a.keys()) & set(tokens_b.keys())
    if not common:
        return 0.0

    dot_product = sum(tokens_a[w] * tokens_b[w] for w in common)
    norm_a = sum(v ** 2 for v in tokens_a.values()) ** 0.5
    norm_b = sum(v ** 2 for v in tokens_b.values()) ** 0.5

    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot_product / (norm_a * norm_b)


# ===================================================================
#  CITATION COMPARISON
# ===================================================================

def compare_citations(
    citations_a: dict,
    citations_b: dict,
) -> CitationOverlap:
    """
    Compare citation sets between two documents.

    Expects dicts with keys 'cases' and 'statutes',
    each containing lists of citation strings.
    """
    cases_a = set(citations_a.get("cases", []))
    cases_b = set(citations_b.get("cases", []))
    statutes_a = set(citations_a.get("statutes", []))
    statutes_b = set(citations_b.get("statutes", []))

    all_a = cases_a | statutes_a
    all_b = cases_b | statutes_b
    all_union = all_a | all_b

    overlap = CitationOverlap(
        shared_cases=sorted(cases_a & cases_b),
        shared_statutes=sorted(statutes_a & statutes_b),
        only_in_a=sorted(all_a - all_b),
        only_in_b=sorted(all_b - all_a),
        overlap_ratio=len(all_a & all_b) / len(all_union) if all_union else 0.0,
    )
    return overlap


# ===================================================================
#  SHARED LEGAL TERMS
# ===================================================================

LEGAL_TERMS_FOR_COMPARISON = [
    "רשלנות", "חובת זהירות", "גרם הפרה", "הפרת חוזה", "עשיית עושר",
    "תום לב", "סבירות", "מידתיות", "שיקול דעת", "נטל ההוכחה",
    "ראיות", "חזקה", "דחייה", "קבלה", "פיצוי", "שיפוי",
    "ביטול", "אכיפה", "התיישנות", "שיהוי", "מניעות", "השתק",
    "חריג", "סייג", "פטור", "אחריות", "אשם תורם",
    "נזק ישיר", "נזק עקיף", "נזק כללי", "נזק מיוחד",
    "הרמת מסך", "חובת אמון", "חובת גילוי", "חובת תום לב",
    "זכות חוקתית", "פסקת הגבלה", "מבחן המידתיות",
    "עקרון החוקיות", "עקרון הפומביות", "כלל הצדק הטבעי",
]


def find_shared_legal_terms(text_a: str, text_b: str) -> list[str]:
    """Find legal terms that appear in both documents."""
    shared = []
    for term in LEGAL_TERMS_FOR_COMPARISON:
        if term in text_a and term in text_b:
            shared.append(term)
    return shared


# ===================================================================
#  STRUCTURAL COMPARISON
# ===================================================================

def compare_structure(structure_a: dict, structure_b: dict) -> dict:
    """
    Compare the structure of two parsed documents.

    Expects dicts with:
      - type: document type string
      - sections: list of section dicts with 'type' and 'title' keys
    """
    type_a = structure_a.get("type", "unknown")
    type_b = structure_b.get("type", "unknown")

    sections_a = {s.get("type", "") for s in structure_a.get("sections", [])}
    sections_b = {s.get("type", "") for s in structure_b.get("sections", [])}

    return {
        "same_document_type": type_a == type_b,
        "type_a": type_a,
        "type_b": type_b,
        "shared_sections": sorted(sections_a & sections_b),
        "only_in_a": sorted(sections_a - sections_b),
        "only_in_b": sorted(sections_b - sections_a),
        "section_overlap": (
            len(sections_a & sections_b) / len(sections_a | sections_b)
            if sections_a | sections_b else 0.0
        ),
    }


# ===================================================================
#  FULL COMPARISON
# ===================================================================

def compare_documents(
    text_a: str,
    text_b: str,
    file_a: str = "Document A",
    file_b: str = "Document B",
    citations_a: dict | None = None,
    citations_b: dict | None = None,
    structure_a: dict | None = None,
    structure_b: dict | None = None,
) -> ComparisonResult:
    """
    Full comparison of two legal documents.

    Computes:
      - Text similarity (Jaccard + cosine)
      - Citation overlap (if citation dicts provided)
      - Shared legal terms
      - Structural difference (if structure dicts provided)
    """
    # Text similarity (average of two methods)
    j_sim = jaccard_similarity(text_a, text_b)
    c_sim = cosine_similarity_bow(text_a, text_b)
    text_sim = (j_sim + c_sim) / 2.0

    # Citation overlap
    cit_overlap = None
    if citations_a and citations_b:
        cit_overlap = compare_citations(citations_a, citations_b)

    # Shared terms
    shared = find_shared_legal_terms(text_a, text_b)

    # Structural diff
    struct_diff = {}
    if structure_a and structure_b:
        struct_diff = compare_structure(structure_a, structure_b)

    # Build summary
    summary_parts = [f"דמיון טקסטואלי: {text_sim:.1%}"]
    if cit_overlap:
        summary_parts.append(
            f"חפיפת אזכורים: {cit_overlap.overlap_ratio:.1%} "
            f"({len(cit_overlap.shared_cases)} פסקי דין משותפים, "
            f"{len(cit_overlap.shared_statutes)} חוקים משותפים)"
        )
    summary_parts.append(f"מונחים משפטיים משותפים: {len(shared)}")

    result = ComparisonResult(
        file_a=file_a,
        file_b=file_b,
        text_similarity=text_sim,
        citation_overlap=cit_overlap,
        shared_terms=shared,
        structural_diff=struct_diff,
        summary=" | ".join(summary_parts),
    )

    logger.info("Comparison: %s vs %s → similarity=%.3f", file_a, file_b, text_sim)
    return result


# ===================================================================
#  PRECEDENT CHAIN BUILDER
# ===================================================================

def build_precedent_chain(
    documents: list[dict],
) -> PrecedentChain:
    """
    Build a precedent chain from multiple analyzed documents.

    Each document dict should have:
      - file: filename
      - citations: dict with 'cases' key (list of case citation strings)

    Returns a PrecedentChain showing which citations are shared
    across documents and how they relate.
    """
    chain = PrecedentChain()

    for doc in documents:
        file_name = doc.get("file", "unknown")
        cases = doc.get("citations", {}).get("cases", [])

        for case_cite in cases:
            # Normalize citation for comparison
            normalized = re.sub(r"\s+", " ", case_cite.strip())

            if normalized not in chain.nodes:
                chain.nodes[normalized] = PrecedentNode(citation=normalized)

            node = chain.nodes[normalized]
            if file_name not in node.document_sources:
                node.document_sources.append(file_name)

    # Build cited_by relationships  –  if a citation appears in multiple docs,
    # all those docs "cite" that precedent.
    for cite, node in chain.nodes.items():
        node.cited_by = node.document_sources.copy()

    logger.info(
        "Precedent chain: %d unique citations across %d documents",
        len(chain.nodes), len(documents),
    )
    return chain
