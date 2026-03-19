"""
Cross-Document Synthesizer – סינתזה חוצת-מסמכים.

Aggregates and synthesizes analysis from ALL ingested documents:
  - Unified case summary across documents
  - Recurring legal arguments & themes
  - Contradictions and tensions between documents
  - Precedent network (which cases cite which)
  - Common statutory references
  - Argument strength mapping
  - Trend analysis
  - Key takeaways
"""
from __future__ import annotations

import json
import logging
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger("LegalAgent.Synthesizer")


# ===================================================================
#  DATA STRUCTURES
# ===================================================================

@dataclass
class DocumentSummary:
    """Minimal summary per document for synthesis."""
    file_name: str = ""
    doc_type: str = ""
    primary_area: str = ""
    summary: str = ""
    decision: str = ""
    key_arguments: list[str] = field(default_factory=list)
    legal_principles: list[str] = field(default_factory=list)
    citations_cases: list[str] = field(default_factory=list)
    citations_statutes: list[str] = field(default_factory=list)
    legal_areas: list[str] = field(default_factory=list)
    char_count: int = 0
    quality_score: float = 0.0


@dataclass
class ArgumentCluster:
    """A cluster of related arguments across documents."""
    theme: str
    arguments: list[str] = field(default_factory=list)
    source_documents: list[str] = field(default_factory=list)
    frequency: int = 0
    supporting_count: int = 0
    opposing_count: int = 0


@dataclass
class Contradiction:
    """A contradiction or tension between documents."""
    topic: str
    position_a: str
    position_b: str
    document_a: str
    document_b: str
    significance: str = ""  # "high" | "medium" | "low"


@dataclass
class PrecedentNetwork:
    """Network of precedent citations across documents."""
    # Case → list of documents that cite it
    case_to_documents: dict = field(default_factory=dict)
    # Most cited cases
    most_cited: list[tuple] = field(default_factory=list)
    # Most cited statutes
    most_cited_statutes: list[tuple] = field(default_factory=list)
    # Citation chains
    citation_chains: list[list[str]] = field(default_factory=list)


@dataclass
class SynthesisResult:
    """Complete synthesis of all analyzed documents."""
    # Overview
    total_documents: int = 0
    document_types: dict = field(default_factory=dict)
    legal_areas: dict = field(default_factory=dict)
    date_range: str = ""

    # Unified narrative
    executive_summary: str = ""
    key_findings: list[str] = field(default_factory=list)

    # Thematic analysis
    argument_clusters: list[ArgumentCluster] = field(default_factory=list)
    recurring_principles: list[str] = field(default_factory=list)

    # Contradictions
    contradictions: list[Contradiction] = field(default_factory=list)

    # Precedent analysis
    precedent_network: PrecedentNetwork = field(default_factory=PrecedentNetwork)

    # Statistics
    total_citations: int = 0
    total_events: int = 0
    avg_quality: float = 0.0

    # Document summaries
    per_document: list[DocumentSummary] = field(default_factory=list)

    # LLM synthesis
    llm_synthesis: str = ""
    provider: str = ""
    model: str = ""


# ===================================================================
#  CORE ENGINE
# ===================================================================

def _load_all_analyses(output_dir: Path) -> list[dict]:
    """Load all analysis JSON files."""
    files = sorted(output_dir.glob("*_full_analysis.json"))
    analyses = []
    for f in files:
        try:
            with open(f, "r", encoding="utf-8") as fh:
                analyses.append(json.load(fh))
        except Exception as e:
            logger.warning("Failed to load %s: %s", f.name, e)
    return analyses


def _build_document_summaries(analyses: list[dict]) -> list[DocumentSummary]:
    """Extract minimal summaries from each analysis."""
    summaries = []
    for data in analyses:
        llm = data.get("llm_analysis") or {}
        meta = llm.get("metadata", {})
        quality = data.get("text_quality") or {}

        citations = data.get("citations", [])
        cases = [c.get("raw", "") for c in citations if c.get("citation_type") == "case"]
        statutes = [c.get("raw", "") for c in citations if c.get("citation_type") == "statute"]

        areas = [a.get("name", "") for a in data.get("legal_areas", []) if a.get("name")]

        ds = DocumentSummary(
            file_name=data.get("file_name", ""),
            doc_type=data.get("detected_doc_type", meta.get("document_type", "")),
            primary_area=data.get("primary_legal_area", ""),
            summary=llm.get("summary_hebrew", ""),
            decision=llm.get("decision", ""),
            key_arguments=llm.get("key_arguments", []),
            legal_principles=llm.get("legal_principles", []),
            citations_cases=cases,
            citations_statutes=statutes,
            legal_areas=areas,
            char_count=data.get("char_count", 0),
            quality_score=quality.get("quality_score", 0),
        )
        summaries.append(ds)
    return summaries


def _build_precedent_network(summaries: list[DocumentSummary]) -> PrecedentNetwork:
    """Build a network of precedent citations across documents."""
    case_to_docs: dict[str, list[str]] = defaultdict(list)
    statute_to_docs: dict[str, list[str]] = defaultdict(list)

    for ds in summaries:
        for case in ds.citations_cases:
            if case:
                case_to_docs[case].append(ds.file_name)
        for stat in ds.citations_statutes:
            if stat:
                statute_to_docs[stat].append(ds.file_name)

    # Most cited cases (cited by more than one document)
    most_cited = sorted(
        [(case, docs) for case, docs in case_to_docs.items() if len(docs) > 1],
        key=lambda x: len(x[1]),
        reverse=True,
    )[:20]

    most_cited_statutes = sorted(
        [(stat, docs) for stat, docs in statute_to_docs.items() if len(docs) > 1],
        key=lambda x: len(x[1]),
        reverse=True,
    )[:20]

    return PrecedentNetwork(
        case_to_documents=dict(case_to_docs),
        most_cited=most_cited,
        most_cited_statutes=most_cited_statutes,
    )


def _cluster_arguments(summaries: list[DocumentSummary]) -> list[ArgumentCluster]:
    """Cluster recurring arguments across documents."""
    # Collect all arguments with sources
    all_args: list[tuple[str, str]] = []
    for ds in summaries:
        for arg in ds.key_arguments:
            if arg:
                all_args.append((arg, ds.file_name))

    if not all_args:
        return []

    # Simple keyword-based clustering
    THEME_KEYWORDS = {
        "רשלנות": ["רשלנות", "חובת זהירות", "סטנדרט", "סביר", "אדם סביר"],
        "נזק": ["נזק", "פיצוי", "פיצויים", "שיפוי", "תגמול"],
        "חוזה": ["חוזה", "הסכם", "התחייבות", "הפרה", "ביטול"],
        "ראיות": ["ראיה", "ראיות", "עדות", "נטל הוכחה", "הוכחה"],
        "סמכות": ["סמכות", "שיפוט", "ערכאה", "סמכות עניינית", "סמכות מקומית"],
        "זכויות יסוד": ["זכות", "חוק יסוד", "כבוד האדם", "חירות", "שוויון"],
        "עבודה": ["עבודה", "עובד", "מעסיק", "פיטורין", "שכר", "זכויות עובדים"],
        "מקרקעין": ["מקרקעין", "נכס", "דירה", "טאבו", "רישום", "שכירות"],
        "פרוצדורה": ["תקנ", "סדר דין", "מועד", "התיישנות", "ערעור", "בקשה"],
    }

    clusters: list[ArgumentCluster] = []
    used = set()

    for theme, keywords in THEME_KEYWORDS.items():
        cluster_args = []
        cluster_docs = set()
        for arg, doc in all_args:
            arg_id = id(arg)
            if arg_id not in used:
                arg_lower = arg.lower() if hasattr(arg, 'lower') else arg
                if any(kw in arg_lower for kw in keywords):
                    cluster_args.append(arg)
                    cluster_docs.add(doc)
                    used.add(arg_id)

        if cluster_args:
            clusters.append(ArgumentCluster(
                theme=theme,
                arguments=cluster_args[:10],
                source_documents=list(cluster_docs),
                frequency=len(cluster_args),
            ))

    # Remaining unclustered
    remaining = [(arg, doc) for arg, doc in all_args if id(arg) not in used]
    if remaining:
        clusters.append(ArgumentCluster(
            theme="כללי",
            arguments=[a for a, _ in remaining[:10]],
            source_documents=list(set(d for _, d in remaining)),
            frequency=len(remaining),
        ))

    clusters.sort(key=lambda c: c.frequency, reverse=True)
    return clusters


def _find_recurring_principles(summaries: list[DocumentSummary]) -> list[str]:
    """Find legal principles that appear across multiple documents."""
    principle_counter = Counter()
    for ds in summaries:
        for p in ds.legal_principles:
            if p:
                principle_counter[p] += 1

    # Only those appearing in 2+ documents
    recurring = [p for p, count in principle_counter.most_common(20) if count > 1]
    return recurring if recurring else [p for p, _ in principle_counter.most_common(10)]


def _detect_contradictions(summaries: list[DocumentSummary]) -> list[Contradiction]:
    """Detect potential contradictions between documents."""
    contradictions = []

    # Check decisions that contradict each other on same legal area
    area_groups: dict[str, list[DocumentSummary]] = defaultdict(list)
    for ds in summaries:
        if ds.primary_area:
            area_groups[ds.primary_area].append(ds)

    ACCEPT_WORDS = ["מתקבל", "התקבל", "לקבל", "מזכה", "נעתר"]
    REJECT_WORDS = ["נדח", "נדחה", "לדחות", "מרשיע", "נדחית"]

    for area, docs in area_groups.items():
        if len(docs) < 2:
            continue

        for i, doc_a in enumerate(docs):
            for doc_b in docs[i + 1:]:
                if not doc_a.decision or not doc_b.decision:
                    continue

                a_accepts = any(w in doc_a.decision for w in ACCEPT_WORDS)
                a_rejects = any(w in doc_a.decision for w in REJECT_WORDS)
                b_accepts = any(w in doc_b.decision for w in ACCEPT_WORDS)
                b_rejects = any(w in doc_b.decision for w in REJECT_WORDS)

                if (a_accepts and b_rejects) or (a_rejects and b_accepts):
                    contradictions.append(Contradiction(
                        topic=area,
                        position_a=doc_a.decision[:200],
                        position_b=doc_b.decision[:200],
                        document_a=doc_a.file_name,
                        document_b=doc_b.file_name,
                        significance="high" if area in ("אזרחי", "פלילי") else "medium",
                    ))

    return contradictions[:20]


def _build_executive_summary(summaries: list[DocumentSummary]) -> str:
    """Build a rule-based executive summary."""
    if not summaries:
        return "אין מסמכים לסינתזה."

    n = len(summaries)
    types = Counter(ds.doc_type for ds in summaries if ds.doc_type)
    areas = Counter(ds.primary_area for ds in summaries if ds.primary_area)

    parts = [f"סינתזה של {n} מסמכים משפטיים."]

    if types:
        type_str = ", ".join(f"{t} ({c})" for t, c in types.most_common(5))
        parts.append(f"סוגי מסמכים: {type_str}.")

    if areas:
        area_str = ", ".join(f"{a} ({c})" for a, c in areas.most_common(5))
        parts.append(f"תחומים משפטיים: {area_str}.")

    total_citations = sum(len(ds.citations_cases) + len(ds.citations_statutes) for ds in summaries)
    parts.append(f"סה\"כ {total_citations} אזכורים משפטיים.")

    decisions = [ds.decision for ds in summaries if ds.decision]
    if decisions:
        parts.append(f"{len(decisions)} מסמכים כוללים החלטה.")

    return " ".join(parts)


# ===================================================================
#  PUBLIC API
# ===================================================================

def synthesize_all(output_dir: Path | str) -> SynthesisResult:
    """
    Synthesize all analyzed documents into a unified view.

    Args:
        output_dir: Path to the output directory containing analysis JSONs.

    Returns:
        SynthesisResult with aggregated analysis.
    """
    output_dir = Path(output_dir)
    analyses = _load_all_analyses(output_dir)

    if not analyses:
        logger.warning("No analyses found in %s", output_dir)
        return SynthesisResult()

    summaries = _build_document_summaries(analyses)
    precedent_network = _build_precedent_network(summaries)
    argument_clusters = _cluster_arguments(summaries)
    recurring_principles = _find_recurring_principles(summaries)
    contradictions = _detect_contradictions(summaries)
    executive_summary = _build_executive_summary(summaries)

    # Key findings
    key_findings = []
    if precedent_network.most_cited:
        top_case, citing_docs = precedent_network.most_cited[0]
        key_findings.append(f"פסק הדין המצוטט ביותר: {top_case} (מופיע ב-{len(citing_docs)} מסמכים)")
    if argument_clusters:
        key_findings.append(f"נושא מרכזי: {argument_clusters[0].theme} ({argument_clusters[0].frequency} טענות)")
    if contradictions:
        key_findings.append(f"זוהו {len(contradictions)} סתירות/מתחים בין מסמכים")
    if recurring_principles:
        key_findings.append(f"{len(recurring_principles)} עקרונות משפטיים חוזרים")

    # Statistics
    type_counts = Counter(ds.doc_type for ds in summaries if ds.doc_type)
    area_counts = Counter(ds.primary_area for ds in summaries if ds.primary_area)
    total_cit = sum(len(ds.citations_cases) + len(ds.citations_statutes) for ds in summaries)
    avg_quality = sum(ds.quality_score for ds in summaries) / len(summaries) if summaries else 0

    result = SynthesisResult(
        total_documents=len(summaries),
        document_types=dict(type_counts),
        legal_areas=dict(area_counts),
        executive_summary=executive_summary,
        key_findings=key_findings,
        argument_clusters=argument_clusters,
        recurring_principles=recurring_principles,
        contradictions=contradictions,
        precedent_network=precedent_network,
        total_citations=total_cit,
        avg_quality=avg_quality,
        per_document=summaries,
    )

    logger.info(
        "Synthesis: %d docs, %d citations, %d argument clusters, %d contradictions",
        len(summaries), total_cit, len(argument_clusters), len(contradictions),
    )

    return result


def synthesize_with_llm(output_dir: Path | str) -> SynthesisResult:
    """
    Synthesize all documents with LLM enhancement.

    Uses rule-based synthesis first, then sends summaries to LLM
    for a narrative synthesis.
    """
    result = synthesize_all(output_dir)

    from src.config import cfg
    if not cfg.has_any_llm or not result.per_document:
        return result

    from src.llm_analyzer import call_llm

    # Prepare compact summaries for LLM
    doc_briefs = []
    for ds in result.per_document:
        brief = f"• {ds.file_name} ({ds.doc_type}, {ds.primary_area}): {ds.summary[:200]}"
        if ds.decision:
            brief += f" | החלטה: {ds.decision[:100]}"
        doc_briefs.append(brief)

    system_prompt = """אתה מומחה לניתוח משפטי. עליך ליצור סינתזה מקיפה של מספר מסמכים משפטיים.

החזר JSON בלבד:
{
  "executive_summary": "סינתזה כוללת של כל החומר (5-10 משפטים). כלול: מה עולה מכלל המסמכים, מה המגמה, מה הקו המנחה",
  "key_patterns": ["דפוס/מגמה 1", "דפוס 2"],
  "conflicts": ["סתירה/מתח 1 בין מסמכים"],
  "overall_assessment": "הערכה כוללת של מצב התיק/הנושא",
  "recommendations": ["המלצה 1", "המלצה 2"],
  "risk_areas": ["סיכון 1", "סיכון 2"],
  "strength_areas": ["חוזק 1", "חוזק 2"]
}"""

    user_prompt = f"""נתח ובצע סינתזה של {len(doc_briefs)} מסמכים משפטיים:

{chr(10).join(doc_briefs)}

ממצאים ראשוניים:
- עקרונות חוזרים: {', '.join(result.recurring_principles[:5]) if result.recurring_principles else 'לא זוהו'}
- נושאים מרכזיים: {', '.join(c.theme for c in result.argument_clusters[:3]) if result.argument_clusters else 'לא זוהו'}
- סתירות: {len(result.contradictions)} סתירות זוהו
"""

    try:
        raw, provider, model = call_llm(system_prompt, user_prompt)
        from src.llm_analyzer import strip_llm_json
        clean = strip_llm_json(raw)

        llm_data = json.loads(clean)
        result.llm_synthesis = llm_data.get("executive_summary", "")
        result.executive_summary = llm_data.get("executive_summary", result.executive_summary)

        # Enrich key findings
        for pattern in llm_data.get("key_patterns", []):
            result.key_findings.append(f"🔍 {pattern}")
        for rec in llm_data.get("recommendations", []):
            result.key_findings.append(f"💡 {rec}")

        result.provider = provider
        result.model = model

        logger.info("LLM synthesis complete via %s", provider)

    except Exception as e:
        logger.warning("LLM synthesis failed: %s", e)

    return result


def synthesis_to_dict(result: SynthesisResult) -> dict:
    """Convert synthesis result to a serializable dict."""
    return {
        "total_documents": result.total_documents,
        "document_types": result.document_types,
        "legal_areas": result.legal_areas,
        "executive_summary": result.executive_summary,
        "key_findings": result.key_findings,
        "argument_clusters": [
            {
                "theme": c.theme,
                "arguments": c.arguments,
                "source_documents": c.source_documents,
                "frequency": c.frequency,
            }
            for c in result.argument_clusters
        ],
        "recurring_principles": result.recurring_principles,
        "contradictions": [
            {
                "topic": c.topic,
                "position_a": c.position_a,
                "position_b": c.position_b,
                "document_a": c.document_a,
                "document_b": c.document_b,
                "significance": c.significance,
            }
            for c in result.contradictions
        ],
        "precedent_network": {
            "most_cited_cases": [
                {"case": case, "cited_by": docs}
                for case, docs in result.precedent_network.most_cited
            ],
            "most_cited_statutes": [
                {"statute": stat, "cited_by": docs}
                for stat, docs in result.precedent_network.most_cited_statutes
            ],
        },
        "total_citations": result.total_citations,
        "avg_quality": result.avg_quality,
        "per_document": [
            {
                "file_name": ds.file_name,
                "doc_type": ds.doc_type,
                "primary_area": ds.primary_area,
                "summary": ds.summary,
                "decision": ds.decision,
            }
            for ds in result.per_document
        ],
        "llm_synthesis": result.llm_synthesis,
        "provider": result.provider,
    }
