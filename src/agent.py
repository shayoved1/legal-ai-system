"""
Legal Agent – Orchestrator (v3).

The Agent ties everything together with a clean, ordered pipeline:

  INGEST PIPELINE (per document):
    Step 1 – Extract text from PDF (multi-method fallback)
    Step 2 – Hebrew text cleanup (normalize, expand abbreviations, remove nikud)
    Step 3 – Text quality assessment
    Step 4 – Document structure detection & section parsing
    Step 5 – Citation extraction (case law, statutes, regulations)
    Step 6 – Legal area classification (from knowledge base)
    Step 7 – Timeline extraction (dates, events, deadlines)
    Step 8 – Legal term counting
    Step 9 – LLM deep analysis (type, summary, entities, reasoning)
    Step 10 – Ratio decidendi extraction (binding principle, obiter, holdings)
    Step 11 – Embed into vector store (chunked)
    Step 12 – Save full record to JSON

  QUERY PIPELINE:
    question → semantic search → LLM answer with sources

  COMPARISON PIPELINE:
    doc A + doc B → text similarity + citation overlap + term overlap → report

  SYNTHESIS PIPELINE:
    all docs → aggregate analysis → patterns → contradictions → summary

  CLIENT EXPLANATION PIPELINE:
    analysis → plain-language explanation → client document

  RISK ANALYSIS PIPELINE:
    analysis → argument strength → risks → strategy → recommendations

  COLLABORATIVE REASONING:
    interactive sessions → hypothesis testing → IRAC → strategy

This is the main entry point for programmatic use and for the Streamlit UI.
"""
from __future__ import annotations

import json
import logging
import hashlib
from pathlib import Path
from datetime import datetime

from src.config import cfg
from src.models import (
    DocumentRecord, LegalTerm, LLMAnalysis, QueryResult,
    Citation, DocumentSection, TimelineEvent, TextQuality,
    ComparisonRecord,
)

logger = logging.getLogger("LegalAgent.Agent")

# Total number of steps in the ingest pipeline
TOTAL_STEPS = 12


# ===================================================================
#  INGEST PIPELINE
# ===================================================================

def ingest_pdf(pdf_path: str | Path, skip_llm: bool = False) -> DocumentRecord | None:
    """
    Full ingestion pipeline for a single PDF.

    Runs the ordered pipeline:
      1. Extract → 2. Clean → 3. Quality → 4. Structure → 5. Citations →
      6. Legal area → 7. Timeline → 8. Terms → 9. LLM → 10. Embed → 11. Save

    Args:
        pdf_path: Path to the PDF file.
        skip_llm: If True, skip LLM analysis (offline mode).

    Returns:
        DocumentRecord or None if extraction failed.
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        logger.error("File not found: %s", pdf_path)
        return None

    logger.info("=" * 64)
    logger.info("  INGESTING: %s", pdf_path.name)
    logger.info("=" * 64)

    # ------------------------------------------------------------------
    # Step 1/12 – Extract text from PDF
    # ------------------------------------------------------------------
    import sys
    _scripts_path = str(cfg.BASE_DIR / "scripts")
    if _scripts_path not in sys.path:
        sys.path.insert(0, _scripts_path)
    from legal_pdf_analyzer import extract_text, find_legal_terms

    text, method = extract_text(pdf_path)
    if not text or len(text.strip()) < 10:
        logger.warning("  ✗ [1/%d] Text extraction failed for %s", TOTAL_STEPS, pdf_path.name)
        return None
    logger.info("  ✓ [1/%d] Text extracted (%s) – %d chars", TOTAL_STEPS, method, len(text))

    # ------------------------------------------------------------------
    # Step 2/11 – Hebrew text cleanup
    # ------------------------------------------------------------------
    from src.hebrew_processor import normalize_legal_text

    clean_text = normalize_legal_text(text)
    logger.info("  ✓ [2/%d] Hebrew normalization – %d → %d chars", TOTAL_STEPS, len(text), len(clean_text))

    # ------------------------------------------------------------------
    # Step 3/11 – Text quality assessment
    # ------------------------------------------------------------------
    from src.hebrew_processor import assess_text_quality

    quality_raw = assess_text_quality(clean_text)
    text_quality = TextQuality(
        hebrew_ratio=quality_raw.get("hebrew_ratio", 0),
        is_garbled=quality_raw.get("garbled_ratio", 0) > 0.1,
        has_structure=quality_raw.get("has_legal_structure", False),
        quality_score=quality_raw.get("quality_score", 0),
        issues=quality_raw.get("issues", []),
    )
    logger.info(
        "  ✓ [3/%d] Quality assessment – score=%.0f%%, hebrew=%.0f%%",
        TOTAL_STEPS, text_quality.quality_score * 100, text_quality.hebrew_ratio * 100,
    )

    # ------------------------------------------------------------------
    # Step 4/11 – Document structure detection & section parsing
    # ------------------------------------------------------------------
    from src.document_structure import parse_structure

    structure_result = parse_structure(clean_text, file_name=pdf_path.name)
    detected_doc_type = structure_result.document_type
    sections = [
        DocumentSection(
            section_type=s.section_type,
            title=s.title,
            content=s.content[:2000],  # Limit stored content
            start_pos=s.start_pos,
            end_pos=s.end_pos,
            level=s.level,
        )
        for s in structure_result.sections
    ]
    logger.info(
        "  ✓ [4/%d] Structure – type=%s, %d sections",
        TOTAL_STEPS, detected_doc_type, len(sections),
    )

    # ------------------------------------------------------------------
    # Step 5/11 – Citation extraction
    # ------------------------------------------------------------------
    from src.citation_parser import extract_all_citations

    cite_result = extract_all_citations(clean_text)
    citations = [
        Citation(
            raw=c.raw,
            citation_type=c.citation_type,
            case_type=c.case_type,
            number=c.case_number,
            year=c.year,
            parties=c.parties,
            statute_name=c.statute_name,
            section=c.section_number,
        )
        for c in cite_result.all_citations
    ]
    citations_summary = {
        "cases": len(cite_result.cases),
        "statutes": len(cite_result.statutes),
        "regulations": len(cite_result.regulations),
        "sections": len(cite_result.sections),
        "total": len(cite_result.all_citations),
    }
    logger.info(
        "  ✓ [5/%d] Citations – %d total (%d cases, %d statutes)",
        TOTAL_STEPS, len(citations), len(cite_result.cases), len(cite_result.statutes),
    )

    # ------------------------------------------------------------------
    # Step 6/11 – Legal area classification
    # ------------------------------------------------------------------
    from src.legal_knowledge import classify_legal_areas, LegalArea

    legal_areas = classify_legal_areas(clean_text)
    primary_area = LegalArea.get_primary_area(clean_text)
    logger.info(
        "  ✓ [6/%d] Legal area – primary=%s (%d areas detected)",
        TOTAL_STEPS, primary_area, len(legal_areas),
    )

    # ------------------------------------------------------------------
    # Step 7/11 – Timeline extraction
    # ------------------------------------------------------------------
    from src.timeline import build_timeline

    timeline = build_timeline(clean_text, source_file=pdf_path.name)
    timeline_events = [
        TimelineEvent(
            event_date=e.date,
            date_text=e.date_text,
            description=e.description[:300],
            category=e.category,
            confidence=e.confidence,
        )
        for e in timeline.sorted_events
    ]
    logger.info(
        "  ✓ [7/%d] Timeline – %d events extracted",
        TOTAL_STEPS, len(timeline_events),
    )

    # ------------------------------------------------------------------
    # Step 8/11 – Legal term counting
    # ------------------------------------------------------------------
    term_results = find_legal_terms(clean_text)
    legal_terms = [LegalTerm(term=t["term"], count=t["count"]) for t in term_results]
    logger.info("  ✓ [8/%d] Legal terms – %d found", TOTAL_STEPS, len(legal_terms))

    # ------------------------------------------------------------------
    # Step 9/12 – LLM deep analysis
    # ------------------------------------------------------------------
    llm_analysis = None
    if not skip_llm and cfg.has_any_llm:
        from src.llm_analyzer import analyze_document
        try:
            llm_analysis = analyze_document(clean_text, pdf_path.name)
            logger.info("  ✓ [9/%d] LLM analysis complete (confidence=%.0f%%)",
                        TOTAL_STEPS, (llm_analysis.confidence or 0) * 100)
        except Exception as e:
            logger.error("  ✗ [9/%d] LLM analysis failed: %s", TOTAL_STEPS, e)
    else:
        reason = "--skip-llm" if skip_llm else "no API key"
        logger.info("  ⊘ [9/%d] LLM analysis skipped (%s)", TOTAL_STEPS, reason)

    # ------------------------------------------------------------------
    # Step 10/12 – Ratio decidendi extraction (rulings & decisions only)
    # ------------------------------------------------------------------
    ratio_data = {}
    _RATIO_DOC_TYPES = {"ruling", "appeal"}
    _should_extract_ratio = (
        detected_doc_type in _RATIO_DOC_TYPES
        or (llm_analysis and llm_analysis.metadata
            and llm_analysis.metadata.document_type.value in ("פסק_דין", "החלטה"))
    )
    if _should_extract_ratio:
        try:
            from src.ratio_extractor import extract_ratio, extract_ratio_with_llm
            if not skip_llm and cfg.has_any_llm:
                ratio_data = extract_ratio_with_llm(clean_text, pdf_path.name)
            else:
                ratio_result = extract_ratio(clean_text)
                from src.ratio_extractor import _ratio_to_dict
                ratio_data = _ratio_to_dict(ratio_result)
            logger.info("  ✓ [10/%d] Ratio extraction – confidence=%.0f%%",
                        TOTAL_STEPS, ratio_data.get("confidence", 0) * 100)
        except Exception as e:
            logger.warning("  ✗ [10/%d] Ratio extraction failed: %s", TOTAL_STEPS, e)
    else:
        logger.info("  ⊘ [10/%d] Ratio extraction skipped (doc type: %s – not a ruling)",
                    TOTAL_STEPS, detected_doc_type)

    # ------------------------------------------------------------------
    # Step 11/12 – Embed in vector store
    # ------------------------------------------------------------------
    embedded = False
    num_chunks = 0
    try:
        from src.vector_store import add_document

        embed_meta = {
            "document_type": detected_doc_type,
            "primary_legal_area": primary_area,
        }
        if llm_analysis and llm_analysis.metadata:
            if llm_analysis.metadata.case_number:
                embed_meta["case_number"] = llm_analysis.metadata.case_number
            if llm_analysis.metadata.date:
                embed_meta["date"] = llm_analysis.metadata.date

        num_chunks = add_document(clean_text, pdf_path.name, metadata=embed_meta)
        embedded = num_chunks > 0
        logger.info("  ✓ [11/%d] Embedded %d chunks into vector store", TOTAL_STEPS, num_chunks)
    except Exception as e:
        logger.warning("  ✗ [11/%d] Embedding failed: %s", TOTAL_STEPS, e)

    # ------------------------------------------------------------------
    # Step 12/12 – Build & save record
    # ------------------------------------------------------------------
    doc_id = hashlib.md5(str(pdf_path).encode()).hexdigest()[:12]

    record = DocumentRecord(
        id=doc_id,
        file_name=pdf_path.name,
        file_path=str(pdf_path),
        extraction_method=method or "",
        char_count=len(clean_text),
        word_count=len(clean_text.split()),
        text_preview=clean_text[:500],
        full_text=clean_text,
        text_quality=text_quality,
        legal_terms=legal_terms,
        citations=citations,
        citations_summary=citations_summary,
        sections=sections,
        detected_doc_type=detected_doc_type,
        timeline_events=timeline_events,
        legal_areas=legal_areas[:5],  # Top 5
        primary_legal_area=primary_area,
        llm_analysis=llm_analysis,
        ratio_analysis=ratio_data,
        embedded=embedded,
        num_chunks=num_chunks,
    )

    out_file = cfg.OUTPUT_DIR / f"{pdf_path.stem}_full_analysis.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(record.model_dump(mode="json"), f, ensure_ascii=False, indent=2, default=str)

    logger.info("  ✓ [12/%d] Saved → %s", TOTAL_STEPS, out_file.name)
    logger.info("  DONE: %s | %s | %d chars | %d citations | %d events",
                pdf_path.name, detected_doc_type, len(clean_text),
                len(citations), len(timeline_events))

    return record


def ingest_all(pdf_dir: str | Path | None = None, skip_llm: bool = False) -> list[DocumentRecord]:
    """
    Ingest all PDFs in a directory.
    Skips PDFs that already have an analysis file (unless re-analysis is forced).

    Returns list of successfully processed DocumentRecords.
    """
    scan_dir = Path(pdf_dir) if pdf_dir else cfg.PDF_DIR
    pdfs = sorted(scan_dir.glob("*.pdf"))

    if not pdfs:
        logger.warning("No PDFs found in %s", scan_dir)
        return []

    # Filter out already-analyzed PDFs
    new_pdfs = []
    skipped = []
    for pdf in pdfs:
        analysis_file = cfg.OUTPUT_DIR / f"{pdf.stem}_full_analysis.json"
        if analysis_file.exists():
            skipped.append(pdf.name)
        else:
            new_pdfs.append(pdf)

    if skipped:
        logger.info("Skipping %d already-analyzed PDF(s): %s", len(skipped), ", ".join(skipped))

    if not new_pdfs:
        logger.info("All %d PDFs already analyzed – nothing to do.", len(pdfs))
        return []

    logger.info("Found %d new PDF(s) to analyze (out of %d total)", len(new_pdfs), len(pdfs))
    results = []
    failed = []

    for i, pdf in enumerate(new_pdfs, 1):
        logger.info("\n[DOC %d/%d] %s", i, len(new_pdfs), pdf.name)
        try:
            record = ingest_pdf(pdf, skip_llm=skip_llm)
            if record:
                results.append(record)
            else:
                failed.append(pdf.name)
        except Exception as e:
            logger.error("Failed to ingest %s: %s", pdf.name, e)
            failed.append(pdf.name)

    # Write summary
    summary = {
        "scan_date": datetime.now().isoformat(),
        "total_pdfs": len(pdfs),
        "successful": len(results),
        "failed": len(failed),
        "failed_files": failed,
        "documents": [
            {
                "file": r.file_name,
                "type": r.detected_doc_type,
                "llm_type": r.llm_analysis.metadata.document_type.value if r.llm_analysis else "N/A",
                "primary_area": r.primary_legal_area,
                "chars": r.char_count,
                "terms": len(r.legal_terms),
                "citations": len(r.citations),
                "events": len(r.timeline_events),
                "embedded": r.embedded,
                "quality": r.text_quality.quality_score if r.text_quality else 0,
            }
            for r in results
        ],
    }
    summary_file = cfg.OUTPUT_DIR / f"ingest_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(summary_file, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    logger.info("")
    logger.info("═" * 64)
    logger.info("  INGEST COMPLETE: %d/%d PDFs processed", len(results), len(pdfs))
    if failed:
        logger.warning("  Failed: %s", ", ".join(failed))
    logger.info("  Summary: %s", summary_file)
    logger.info("═" * 64)

    return results


# ===================================================================
#  QUERY PIPELINE
# ===================================================================

def ask(question: str, top_k: int | None = None) -> QueryResult:
    """
    Ask a legal question – searches vector store and answers with LLM.
    """
    from src.vector_store import search
    from src.llm_analyzer import answer_question

    top_k = top_k or cfg.TOP_K_RESULTS

    logger.info("Question: %s", question)

    # Step 1: Retrieve relevant chunks
    chunks = search(question, top_k=top_k)
    if not chunks:
        return QueryResult(
            question=question,
            answer="לא נמצאו מסמכים רלוונטיים במאגר. נא לטעון מסמכים תחילה.",
            sources=[],
            confidence=0.0,
        )

    logger.info("  Retrieved %d relevant chunks", len(chunks))

    # Step 2: Ask LLM with context
    answer, provider, model = answer_question(question, chunks)

    sources = [
        {"source": c["source"], "score": c["score"], "preview": c["text"][:200]}
        for c in chunks
    ]

    return QueryResult(
        question=question,
        answer=answer,
        sources=sources,
        confidence=max(c["score"] for c in chunks) if chunks else 0.0,
        provider=provider,
    )


# ===================================================================
#  COMPARISON PIPELINE
# ===================================================================

def compare_documents(file_a: str, file_b: str) -> ComparisonRecord | None:
    """
    Compare two previously analyzed documents.

    Loads their analysis JSONs and runs the comparison engine.
    """
    from src.comparison import compare_documents as _compare, compare_citations
    from src.citation_parser import extract_all_citations

    path_a = cfg.OUTPUT_DIR / f"{Path(file_a).stem}_full_analysis.json"
    path_b = cfg.OUTPUT_DIR / f"{Path(file_b).stem}_full_analysis.json"

    if not path_a.exists() or not path_b.exists():
        logger.error("Analysis files not found. Ingest both documents first.")
        return None

    with open(path_a, "r", encoding="utf-8") as f:
        data_a = json.load(f)
    with open(path_b, "r", encoding="utf-8") as f:
        data_b = json.load(f)

    text_a = data_a.get("full_text", "")
    text_b = data_b.get("full_text", "")

    # Build citation dicts
    cit_a = extract_all_citations(text_a)
    cit_b = extract_all_citations(text_b)

    citations_a = {
        "cases": [c.raw for c in cit_a.cases],
        "statutes": [c.raw for c in cit_a.statutes],
    }
    citations_b = {
        "cases": [c.raw for c in cit_b.cases],
        "statutes": [c.raw for c in cit_b.statutes],
    }

    # Build structure dicts from analysis data
    structure_a = {"type": data_a.get("detected_doc_type", ""), "sections": data_a.get("sections", [])}
    structure_b = {"type": data_b.get("detected_doc_type", ""), "sections": data_b.get("sections", [])}

    result = _compare(
        text_a, text_b,
        file_a=file_a, file_b=file_b,
        citations_a=citations_a, citations_b=citations_b,
        structure_a=structure_a, structure_b=structure_b,
    )

    record = ComparisonRecord(
        file_a=file_a,
        file_b=file_b,
        text_similarity=result.text_similarity,
        citation_overlap_ratio=result.citation_overlap.overlap_ratio if result.citation_overlap else 0.0,
        shared_cases=result.citation_overlap.shared_cases if result.citation_overlap else [],
        shared_statutes=result.citation_overlap.shared_statutes if result.citation_overlap else [],
        shared_legal_terms=result.shared_terms,
        structural_diff=result.structural_diff,
        summary=result.summary,
    )

    # Save comparison
    out_name = f"comparison_{Path(file_a).stem}_vs_{Path(file_b).stem}.json"
    out_file = cfg.OUTPUT_DIR / out_name
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(record.model_dump(mode="json"), f, ensure_ascii=False, indent=2, default=str)
    logger.info("Comparison saved → %s", out_file.name)

    return record


# ===================================================================
#  REPORT GENERATION
# ===================================================================

def generate_report(file_name: str, report_type: str = "summary") -> str | None:
    """
    Generate a professional report for an analyzed document.

    Args:
        file_name: Name of the analyzed file (stem or with .pdf).
        report_type: "summary" or "register".

    Returns:
        Path to the generated report file, or None.
    """
    from src.report_generator import generate_case_summary, save_report_markdown, save_report_docx

    stem = Path(file_name).stem
    analysis_path = cfg.OUTPUT_DIR / f"{stem}_full_analysis.json"

    if not analysis_path.exists():
        logger.error("Analysis not found: %s", analysis_path)
        return None

    with open(analysis_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Build citations dict with actual citation strings grouped by type
    raw_citations = data.get("citations", [])
    citations_by_type = {"cases": [], "statutes": [], "regulations": [], "sections": []}
    for c in raw_citations:
        raw = c.get("raw", "")
        ctype = c.get("citation_type", "")
        if ctype == "case":
            citations_by_type["cases"].append(raw)
        elif ctype == "statute":
            citations_by_type["statutes"].append(raw)
        elif ctype == "regulation":
            citations_by_type["regulations"].append(raw)
        elif ctype == "section":
            citations_by_type["sections"].append(raw)
        else:
            citations_by_type.setdefault("other", []).append(raw)

    report = generate_case_summary(
        document_record=data,
        analysis=data.get("llm_analysis"),
        citations=citations_by_type,
        structure={"sections": data.get("sections", []), "type": data.get("detected_doc_type", "")},
        timeline={"events": [e for e in data.get("timeline_events", [])]},
    )

    md_path = save_report_markdown(report, cfg.OUTPUT_DIR / "reports")

    # Try DOCX too
    docx_path = save_report_docx(report, cfg.OUTPUT_DIR / "reports")

    return str(md_path)


# ===================================================================
#  SYSTEM STATUS
# ===================================================================

def get_system_status() -> dict:
    """Get full system status report."""
    from src.vector_store import get_stats

    vs_stats = get_stats()

    output_files = list(cfg.OUTPUT_DIR.glob("*_full_analysis.json"))
    pdf_files = list(cfg.PDF_DIR.glob("*.pdf"))
    report_files = list((cfg.OUTPUT_DIR / "reports").glob("*")) if (cfg.OUTPUT_DIR / "reports").exists() else []

    return {
        "config": cfg.status_report(),
        "pdfs_available": len(pdf_files),
        "analyses_completed": len(output_files),
        "reports_generated": len(report_files),
        "vector_store": vs_stats,
        "pipeline_steps": TOTAL_STEPS,
        "modules": {
            "hebrew_processor": True,
            "citation_parser": True,
            "document_structure": True,
            "legal_knowledge": True,
            "timeline": True,
            "comparison": True,
            "report_generator": True,
            "ratio_extractor": True,
            "synthesizer": True,
            "client_report": True,
            "risk_analyzer": True,
            "collaborative": True,
            "llm_analyzer": cfg.has_any_llm,
            "vector_store": True,
        },
        "ready": cfg.has_any_llm and vs_stats.get("total_documents", 0) > 0,
    }


# ===================================================================
#  SYNTHESIS PIPELINE
# ===================================================================

def synthesize(use_llm: bool = True) -> dict:
    """
    Synthesize all analyzed documents into a unified view.

    Returns dict with aggregated analysis.
    """
    if use_llm:
        from src.synthesizer import synthesize_with_llm, synthesis_to_dict
        result = synthesize_with_llm(cfg.OUTPUT_DIR)
    else:
        from src.synthesizer import synthesize_all, synthesis_to_dict
        result = synthesize_all(cfg.OUTPUT_DIR)

    result_dict = synthesis_to_dict(result)

    # Save
    out_file = cfg.OUTPUT_DIR / "synthesis_report.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(result_dict, f, ensure_ascii=False, indent=2, default=str)
    logger.info("Synthesis saved → %s", out_file.name)

    return result_dict


# ===================================================================
#  CLIENT EXPLANATION PIPELINE
# ===================================================================

def explain_for_client(file_name: str, client_context: str = "", use_llm: bool = True) -> dict:
    """
    Generate a plain-language client explanation for a document.

    Args:
        file_name: Document name (stem or with .pdf)
        client_context: Optional context about client role (תובע/נתבע)
        use_llm: Whether to use LLM for enrichment

    Returns:
        Client explanation dict.
    """
    stem = Path(file_name).stem
    analysis_path = cfg.OUTPUT_DIR / f"{stem}_full_analysis.json"

    if not analysis_path.exists():
        logger.error("Analysis not found: %s", analysis_path)
        return {"error": f"ניתוח לא נמצא עבור {file_name}. יש להריץ ingest תחילה."}

    with open(analysis_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if use_llm:
        from src.client_report import generate_client_explanation_with_llm, explanation_to_dict, explanation_to_markdown
        explanation = generate_client_explanation_with_llm(data, client_context)
    else:
        from src.client_report import generate_client_explanation, explanation_to_dict, explanation_to_markdown
        explanation = generate_client_explanation(data)

    result = explanation_to_dict(explanation)

    # Save
    out_file = cfg.OUTPUT_DIR / f"{stem}_client_explanation.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    # Save markdown version
    md_text = explanation_to_markdown(explanation)
    md_file = cfg.OUTPUT_DIR / "reports" / f"הסבר_ללקוח_{stem}.md"
    md_file.parent.mkdir(parents=True, exist_ok=True)
    md_file.write_text(md_text, encoding="utf-8")

    logger.info("Client explanation saved → %s + %s", out_file.name, md_file.name)
    return result


# ===================================================================
#  RISK ANALYSIS PIPELINE
# ===================================================================

def analyze_document_risk(file_name: str, use_llm: bool = True) -> dict:
    """
    Perform risk analysis on an analyzed document.

    Args:
        file_name: Document name
        use_llm: Whether to use LLM

    Returns:
        Risk analysis dict.
    """
    stem = Path(file_name).stem
    analysis_path = cfg.OUTPUT_DIR / f"{stem}_full_analysis.json"

    if not analysis_path.exists():
        logger.error("Analysis not found: %s", analysis_path)
        return {"error": f"ניתוח לא נמצא עבור {file_name}. יש להריץ ingest תחילה."}

    with open(analysis_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if use_llm:
        from src.risk_analyzer import analyze_risk_with_llm, risk_to_dict
        result = analyze_risk_with_llm(data)
    else:
        from src.risk_analyzer import analyze_risk, risk_to_dict
        result = analyze_risk(data)

    result_dict = risk_to_dict(result)

    # Save
    out_file = cfg.OUTPUT_DIR / f"{stem}_risk_analysis.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(result_dict, f, ensure_ascii=False, indent=2)

    logger.info("Risk analysis saved → %s", out_file.name)
    return result_dict


# ===================================================================
#  RATIO EXTRACTION (standalone)
# ===================================================================

def extract_document_ratio(file_name: str, use_llm: bool = True) -> dict:
    """
    Extract ratio decidendi from an analyzed document.

    Args:
        file_name: Document name
        use_llm: Whether to use LLM

    Returns:
        Ratio analysis dict.
    """
    stem = Path(file_name).stem
    analysis_path = cfg.OUTPUT_DIR / f"{stem}_full_analysis.json"

    if not analysis_path.exists():
        logger.error("Analysis not found: %s", analysis_path)
        return {"error": f"ניתוח לא נמצא עבור {file_name}. יש להריץ ingest תחילה."}

    with open(analysis_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    text = data.get("full_text", "")

    if use_llm:
        from src.ratio_extractor import extract_ratio_with_llm
        result = extract_ratio_with_llm(text, file_name)
    else:
        from src.ratio_extractor import extract_ratio, _ratio_to_dict
        result = _ratio_to_dict(extract_ratio(text))

    # Save
    out_file = cfg.OUTPUT_DIR / f"{stem}_ratio_analysis.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, default=str)

    logger.info("Ratio analysis saved → %s", out_file.name)
    return result
