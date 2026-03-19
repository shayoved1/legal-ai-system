"""
Data models for LegalAgent.

Pydantic models that define the structure of documents, analyses,
and query results throughout the system.
"""
from __future__ import annotations
from datetime import datetime, date
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


# ===================================================================
#  Enums
# ===================================================================

class DocumentType(str, Enum):
    COURT_RULING = "פסק_דין"
    COURT_DECISION = "החלטה"
    LAWSUIT = "כתב_תביעה"
    DEFENSE = "כתב_הגנה"
    CONTRACT = "חוזה"
    AGREEMENT = "הסכם"
    LEGAL_OPINION = "חוות_דעת"
    APPEAL = "ערעור"
    MOTION = "בקשה"
    REGULATION = "תקנה"
    STATUTE = "חוק"
    BRIEF = "סיכומים"
    PROTOCOL = "פרוטוקול"
    AFFIDAVIT = "תצהיר"
    OTHER = "אחר"
    UNKNOWN = "לא_מזוהה"


class CourtType(str, Enum):
    SUPREME = "עליון"
    DISTRICT = "מחוזי"
    MAGISTRATE = "שלום"
    LABOR = "עבודה"
    FAMILY = "משפחה"
    MILITARY = "צבאי"
    ADMINISTRATIVE = "מנהלי"
    RABBINICAL = "רבני"
    RELIGIOUS = "דתי"
    UNKNOWN = "לא_מזוהה"


# ===================================================================
#  Core Models
# ===================================================================

class LegalEntity(BaseModel):
    """A named entity extracted from a legal document."""
    entity_type: str = Field(description="judge / party / attorney / court / case_number / date")
    value: str
    role: Optional[str] = Field(default=None, description="e.g. תובע, נתבע, שופט ראשי")


class LegalTerm(BaseModel):
    """A legal term found in the document with its count."""
    term: str
    count: int


class Citation(BaseModel):
    """A legal citation extracted from the document."""
    raw: str = Field(description="Raw citation text as it appears in the document")
    citation_type: str = Field(default="unknown", description="case / statute / regulation / section")
    case_type: Optional[str] = Field(default=None, description="ע\"א, בג\"ץ, ת\"א, etc.")
    number: Optional[str] = None
    year: Optional[str] = None
    parties: Optional[str] = None
    statute_name: Optional[str] = None
    section: Optional[str] = None


class DocumentSection(BaseModel):
    """A structural section of a legal document."""
    section_type: str = Field(description="header / background / arguments / discussion / ruling, etc.")
    title: str = ""
    content: str = ""
    start_pos: int = 0
    end_pos: int = 0
    level: int = 1


class TimelineEvent(BaseModel):
    """A dated event extracted from a document."""
    event_date: Optional[date] = None
    date_text: str = ""
    description: str = ""
    category: str = "כללי"
    confidence: float = 0.0


class TextQuality(BaseModel):
    """Assessment of extracted text quality."""
    hebrew_ratio: float = Field(default=0.0, description="Fraction of Hebrew characters")
    is_garbled: bool = False
    has_structure: bool = False
    quality_score: float = Field(default=0.0, ge=0.0, le=1.0)
    issues: list[str] = Field(default_factory=list)


class DocumentMetadata(BaseModel):
    """Structured metadata extracted from a legal document."""
    document_type: DocumentType = DocumentType.UNKNOWN
    court_type: CourtType = CourtType.UNKNOWN
    case_number: Optional[str] = None
    date: Optional[str] = None
    judge: Optional[str] = None
    judges: list[str] = Field(default_factory=list)
    plaintiff: Optional[str] = None
    defendant: Optional[str] = None
    parties: list[LegalEntity] = Field(default_factory=list)
    subject: Optional[str] = None
    result: Optional[str] = None


class LLMAnalysis(BaseModel):
    """Full LLM-powered analysis of a legal document."""
    summary_hebrew: str = Field(default="", description="תקציר בעברית")
    summary_english: str = Field(default="", description="Summary in English")
    key_arguments: list[str] = Field(default_factory=list, description="טענות מרכזיות")
    court_reasoning: str = Field(default="", description="הנמקת בית המשפט")
    decision: str = Field(default="", description="ההחלטה / התוצאה")
    legal_principles: list[str] = Field(default_factory=list, description="עקרונות משפטיים")
    precedents_cited: list[str] = Field(default_factory=list, description="תקדימים שנזכרו")
    metadata: DocumentMetadata = Field(default_factory=DocumentMetadata)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    provider: str = ""
    model: str = ""


class DocumentRecord(BaseModel):
    """Complete record for a processed document."""
    id: str = Field(description="Unique document identifier")
    file_name: str
    file_path: str
    extraction_method: str = ""
    char_count: int = 0
    word_count: int = 0
    text_preview: str = ""
    full_text: str = ""
    # Pre-processing
    text_quality: Optional[TextQuality] = None
    # Legal term counting
    legal_terms: list[LegalTerm] = Field(default_factory=list)
    # Citation extraction
    citations: list[Citation] = Field(default_factory=list)
    citations_summary: dict = Field(default_factory=dict, description="Counts by citation type")
    # Document structure
    sections: list[DocumentSection] = Field(default_factory=list)
    detected_doc_type: str = ""
    # Timeline
    timeline_events: list[TimelineEvent] = Field(default_factory=list)
    # Legal area classification
    legal_areas: list[dict] = Field(default_factory=list)
    primary_legal_area: str = ""
    # LLM analysis
    llm_analysis: Optional[LLMAnalysis] = None
    # Ratio decidendi
    ratio_analysis: dict = Field(default_factory=dict, description="Ratio decidendi extraction results")
    # Embedding
    embedded: bool = False
    num_chunks: int = 0
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class ComparisonRecord(BaseModel):
    """Record of a comparison between two documents."""
    file_a: str
    file_b: str
    text_similarity: float = 0.0
    citation_overlap_ratio: float = 0.0
    shared_cases: list[str] = Field(default_factory=list)
    shared_statutes: list[str] = Field(default_factory=list)
    shared_legal_terms: list[str] = Field(default_factory=list)
    structural_diff: dict = Field(default_factory=dict)
    summary: str = ""
    created_at: datetime = Field(default_factory=datetime.now)


class QueryResult(BaseModel):
    """Result from the agent answering a question."""
    question: str
    answer: str
    sources: list[dict] = Field(default_factory=list, description="Source docs with relevance")
    confidence: float = 0.0
    provider: str = ""
    timestamp: datetime = Field(default_factory=datetime.now)


# ===================================================================
#  Ratio Decidendi Models
# ===================================================================

class RatioAnalysis(BaseModel):
    """Ratio decidendi analysis of a court ruling."""
    ratio_decidendi: str = Field(default="", description="הרציו – העיקרון המשפטי המרכזי")
    binding_principle: str = Field(default="", description="העיקרון המחייב במשפט אחד")
    obiter_dicta: list[str] = Field(default_factory=list, description="אמרות אגב")
    holdings: list[str] = Field(default_factory=list, description="החלטות אופרטיביות")
    dissenting_opinions: list[str] = Field(default_factory=list, description="דעות מיעוט")
    reasoning_chain: list[str] = Field(default_factory=list, description="שרשרת הנמקה")
    followed_precedents: list[str] = Field(default_factory=list, description="תקדימים שנעקבו")
    distinguished_precedents: list[str] = Field(default_factory=list, description="תקדימים שאובחנו")
    reasoning_type: str = Field(default="", description="סוג ההנמקה")
    practical_implications: str = Field(default="", description="משמעות מעשית")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    provider: str = ""
    model: str = ""


# ===================================================================
#  Synthesis Models
# ===================================================================

class SynthesisRecord(BaseModel):
    """Record of cross-document synthesis."""
    total_documents: int = 0
    document_types: dict = Field(default_factory=dict)
    legal_areas: dict = Field(default_factory=dict)
    executive_summary: str = ""
    key_findings: list[str] = Field(default_factory=list)
    recurring_principles: list[str] = Field(default_factory=list)
    contradictions: list[dict] = Field(default_factory=list)
    most_cited_cases: list[dict] = Field(default_factory=list)
    most_cited_statutes: list[dict] = Field(default_factory=list)
    argument_clusters: list[dict] = Field(default_factory=list)
    total_citations: int = 0
    avg_quality: float = 0.0
    provider: str = ""
    created_at: datetime = Field(default_factory=datetime.now)


# ===================================================================
#  Client Explanation Models
# ===================================================================

class ClientExplanationRecord(BaseModel):
    """Client-facing explanation record."""
    file_name: str = ""
    what_is_this: str = Field(default="", description="מה זה המסמך?")
    what_happened: str = Field(default="", description="מה קרה?")
    what_decided: str = Field(default="", description="מה הוחלט?")
    what_it_means: str = Field(default="", description="מה זה אומר בשבילך?")
    bottom_line: str = Field(default="", description="שורה תחתונה")
    next_steps: list[str] = Field(default_factory=list, description="צעדים הבאים")
    risks: list[str] = Field(default_factory=list, description="סיכונים")
    opportunities: list[str] = Field(default_factory=list, description="הזדמנויות")
    timeline_summary: str = ""
    cost_implications: str = ""
    confidence: float = 0.0
    provider: str = ""


# ===================================================================
#  Risk Analysis Models
# ===================================================================

class RiskAssessmentRecord(BaseModel):
    """Risk analysis record."""
    file_name: str = ""
    overall_strength: str = Field(default="", description="strong / moderate / weak")
    success_probability: float = Field(default=0.0, ge=0.0, le=1.0)
    overall_risk_level: str = Field(default="", description="high / medium / low")
    argument_assessments: list[dict] = Field(default_factory=list)
    risks: list[dict] = Field(default_factory=list)
    strategic_options: list[dict] = Field(default_factory=list)
    primary_recommendation: str = ""
    key_actions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    provider: str = ""
