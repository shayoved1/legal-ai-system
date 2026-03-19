"""
Professional Legal Report Generator.

Generates structured reports in multiple formats:
  - DOCX (Word) – for editing & sharing
  - Plain text (Markdown) – for quick viewing
  - Dict/JSON – for programmatic use

Report types:
  - Case Summary (תמצית תיק)
  - Comparative Analysis (ניתוח השוואתי)
  - Legal Opinion Summary (סיכום חוות דעת)
  - Document Register (רישום מסמכים)
"""
from __future__ import annotations

import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger("LegalAgent.Report")


# ===================================================================
#  REPORT DATA STRUCTURES
# ===================================================================

class ReportSection:
    """A single section of a report."""

    def __init__(self, title: str, content: str = "", level: int = 1):
        self.title = title
        self.content = content
        self.level = level  # 1 = H1, 2 = H2, etc.
        self.subsections: list[ReportSection] = []

    def add_subsection(self, title: str, content: str = "") -> "ReportSection":
        sub = ReportSection(title, content, level=self.level + 1)
        self.subsections.append(sub)
        return sub

    def to_markdown(self) -> str:
        prefix = "#" * min(self.level, 4)
        parts = [f"{prefix} {self.title}", ""]
        if self.content:
            parts.append(self.content)
            parts.append("")
        for sub in self.subsections:
            parts.append(sub.to_markdown())
        return "\n".join(parts)


class Report:
    """A complete report."""

    def __init__(self, title: str, report_type: str):
        self.title = title
        self.report_type = report_type
        self.created_at = datetime.now()
        self.sections: list[ReportSection] = []
        self.metadata: dict = {}

    def add_section(self, title: str, content: str = "") -> ReportSection:
        section = ReportSection(title, content, level=2)
        self.sections.append(section)
        return section

    def to_markdown(self) -> str:
        lines = [
            f"# {self.title}",
            "",
            f"**סוג דוח:** {self.report_type}",
            f"**תאריך:** {self.created_at.strftime('%d/%m/%Y %H:%M')}",
            "",
            "---",
            "",
        ]
        for section in self.sections:
            lines.append(section.to_markdown())
        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "type": self.report_type,
            "created_at": self.created_at.isoformat(),
            "metadata": self.metadata,
            "sections": [
                {
                    "title": s.title,
                    "content": s.content,
                    "subsections": [
                        {"title": ss.title, "content": ss.content}
                        for ss in s.subsections
                    ],
                }
                for s in self.sections
            ],
        }


# ===================================================================
#  REPORT GENERATORS
# ===================================================================

def generate_case_summary(
    document_record: dict,
    analysis: dict | None = None,
    citations: dict | None = None,
    structure: dict | None = None,
    timeline: dict | None = None,
) -> Report:
    """
    Generate a comprehensive case summary report.

    Parameters:
        document_record: dict with file_name, text, metadata, etc.
        analysis: LLM analysis results dict
        citations: Citation extraction results
        structure: Document structure results
        timeline: Timeline extraction results
    """
    file_name = document_record.get("file_name", "unknown")
    report = Report(
        title=f"תמצית מסמך: {file_name}",
        report_type="תמצית תיק",
    )
    report.metadata["source_file"] = file_name

    # --- Basic Info ---
    basic = report.add_section("פרטים בסיסיים")
    # Fields can be at top level OR nested in metadata depending on caller
    meta = document_record.get("metadata", {})
    doc_type = document_record.get("detected_doc_type") or meta.get("document_type", "לא זוהה")
    text_len = document_record.get("char_count") or meta.get("text_length", 0)
    ext_method = document_record.get("extraction_method") or meta.get("extraction_method", "לא ידוע")
    basic.content = "\n".join([
        f"- **שם קובץ:** {file_name}",
        f"- **סוג מסמך:** {doc_type}",
        f"- **אורך טקסט:** {text_len:,} תווים",
        f"- **שיטת חילוץ:** {ext_method}",
    ])

    # --- Summary ---
    if analysis:
        summary_sec = report.add_section("תקציר")
        summary_sec.content = (
            analysis.get("summary_hebrew")
            or analysis.get("summary")
            or "לא זמין"
        )

        # Key arguments / findings
        findings = analysis.get("key_arguments") or analysis.get("key_findings", [])
        if findings:
            findings_sec = report.add_section("טענות / ממצאים עיקריים")
            findings_sec.content = "\n".join(f"- {f}" for f in findings)

        # Entities – from analysis.metadata.parties or top-level document_record entities
        a_meta = analysis.get("metadata", {})
        parties = a_meta.get("parties", []) if isinstance(a_meta, dict) else []
        if not parties:
            # Fallback: check document_record for entities
            parties = document_record.get("entities", [])
        if parties:
            ent_sec = report.add_section("גורמים מעורבים")
            items = []
            for e in parties:
                if isinstance(e, dict):
                    # Entity model uses 'value' (not 'name') for the text
                    val = e.get('value', e.get('name', ''))
                    role = e.get('role', '')
                    items.append(f"- **{val}** ({role})")
                else:
                    items.append(f"- {e}")
            ent_sec.content = "\n".join(items)

        # Legal areas – stored at top level of document_record, not in analysis
        areas = document_record.get("legal_areas", []) or analysis.get("legal_areas", [])
        if areas:
            areas_sec = report.add_section("תחומים משפטיים")
            area_names = []
            for a in areas:
                if isinstance(a, dict):
                    area_names.append(a.get("area", str(a)))
                else:
                    area_names.append(str(a))
            areas_sec.content = ", ".join(area_names)

    # --- Citations ---
    if citations:
        cite_sec = report.add_section("אזכורים משפטיים")
        cases = citations.get("cases", [])
        statutes = citations.get("statutes", [])

        if cases:
            case_sub = cite_sec.add_subsection("פסקי דין")
            case_sub.content = "\n".join(f"- {c}" for c in cases[:20])
        if statutes:
            stat_sub = cite_sec.add_subsection("חוקים ותקנות")
            stat_sub.content = "\n".join(f"- {s}" for s in statutes[:20])

    # --- Structure ---
    if structure:
        struct_sec = report.add_section("מבנה המסמך")
        sections = structure.get("sections", [])
        if sections:
            struct_sec.content = "\n".join(
                f"- {s.get('title', s.get('section_type', 'ללא כותרת'))}"
                for s in sections
            )

    # --- Timeline ---
    if timeline:
        events = timeline.get("events", [])
        if events:
            tl_sec = report.add_section("ציר זמן")
            tl_sec.content = "\n".join(
                f"- **{e.get('date_text', '?')}** – {e.get('description', '')[:100]}"
                for e in events[:15]
            )

    return report


def generate_comparison_report(
    comparison_result: dict,
    file_a: str,
    file_b: str,
) -> Report:
    """
    Generate a comparative analysis report for two documents.
    """
    report = Report(
        title=f"ניתוח השוואתי: {file_a} ↔ {file_b}",
        report_type="ניתוח השוואתי",
    )

    # Overview
    overview = report.add_section("סקירה כללית")
    overview.content = comparison_result.get("summary", "")

    # Similarity
    sim_sec = report.add_section("מדדי דמיון")
    sim_sec.content = "\n".join([
        f"- **דמיון טקסטואלי:** {comparison_result.get('text_similarity', 0):.1%}",
    ])

    # Citations
    cit = comparison_result.get("citation_overlap")
    if cit:
        cit_sec = report.add_section("חפיפת אזכורים")
        cit_sec.content = f"**יחס חפיפה:** {cit.get('overlap_ratio', 0):.1%}\n"
        shared_cases = cit.get("shared_cases", [])
        if shared_cases:
            cit_sub = cit_sec.add_subsection("פסקי דין משותפים")
            cit_sub.content = "\n".join(f"- {c}" for c in shared_cases)

    # Shared terms
    terms = comparison_result.get("shared_terms", [])
    if terms:
        terms_sec = report.add_section("מונחים משפטיים משותפים")
        terms_sec.content = ", ".join(terms)

    # Structure
    struct = comparison_result.get("structural_diff", {})
    if struct:
        struct_sec = report.add_section("השוואה מבנית")
        struct_sec.content = "\n".join([
            f"- **סוג זהה:** {'כן' if struct.get('same_document_type') else 'לא'}",
            f"- **סוג A:** {struct.get('type_a', '?')}",
            f"- **סוג B:** {struct.get('type_b', '?')}",
            f"- **חלקים משותפים:** {', '.join(struct.get('shared_sections', []))}",
        ])

    return report


def generate_document_register(documents: list[dict]) -> Report:
    """
    Generate a document register listing all analyzed documents.
    """
    report = Report(
        title="מרשם מסמכים",
        report_type="מרשם מסמכים",
    )
    report.metadata["total_documents"] = len(documents)

    overview = report.add_section("סקירה")
    overview.content = f"סה\"כ מסמכים: **{len(documents)}**"

    table_sec = report.add_section("רשימת מסמכים")
    rows = []
    for i, doc in enumerate(documents, 1):
        meta = doc.get("metadata", {})
        rows.append(
            f"{i}. **{doc.get('file_name', '?')}** – "
            f"סוג: {meta.get('document_type', '?')}, "
            f"אורך: {meta.get('text_length', 0):,} תווים"
        )
    table_sec.content = "\n".join(rows)

    return report


# ===================================================================
#  EXPORT FUNCTIONS
# ===================================================================

def save_report_markdown(report: Report, output_dir: str | Path) -> Path:
    """Save report as a Markdown file."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    safe_name = report.title.replace(" ", "_").replace(":", "").replace("/", "-")
    timestamp = report.created_at.strftime("%Y%m%d_%H%M%S")
    filename = f"{safe_name}_{timestamp}.md"
    filepath = output_dir / filename

    filepath.write_text(report.to_markdown(), encoding="utf-8")
    logger.info("Report saved: %s", filepath)
    return filepath


def save_report_docx(report: Report, output_dir: str | Path) -> Optional[Path]:
    """
    Save report as a DOCX file.

    Requires python-docx package. Returns None if not available.
    """
    try:
        from docx import Document as DocxDocument
        from docx.shared import Pt
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError:
        logger.warning("python-docx not installed – DOCX export unavailable")
        return None

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    doc = DocxDocument()

    # Title
    title_para = doc.add_heading(report.title, level=0)
    title_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    # Metadata line
    meta_para = doc.add_paragraph()
    meta_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    meta_run = meta_para.add_run(
        f"סוג דוח: {report.report_type}  |  "
        f"תאריך: {report.created_at.strftime('%d/%m/%Y %H:%M')}"
    )
    meta_run.font.size = Pt(10)
    meta_run.italic = True

    doc.add_paragraph("─" * 60)

    # Sections
    for section in report.sections:
        heading = doc.add_heading(section.title, level=1)
        heading.alignment = WD_ALIGN_PARAGRAPH.RIGHT

        if section.content:
            para = doc.add_paragraph(section.content)
            para.alignment = WD_ALIGN_PARAGRAPH.RIGHT

        for sub in section.subsections:
            sub_heading = doc.add_heading(sub.title, level=2)
            sub_heading.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            if sub.content:
                sub_para = doc.add_paragraph(sub.content)
                sub_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    # Save
    safe_name = report.title.replace(" ", "_").replace(":", "").replace("/", "-")
    timestamp = report.created_at.strftime("%Y%m%d_%H%M%S")
    filename = f"{safe_name}_{timestamp}.docx"
    filepath = output_dir / filename

    doc.save(str(filepath))
    logger.info("DOCX report saved: %s", filepath)
    return filepath
