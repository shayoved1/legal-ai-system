"""
LUCK Legal PDF Analyzer
Multi-method PDF text extraction + Hebrew/English legal term analysis.

Usage:
    python legal_pdf_analyzer.py                    # Scan all PDFs in pdfs/ folder
    python legal_pdf_analyzer.py file.pdf            # Analyze a single PDF
    python legal_pdf_analyzer.py --dir /some/path    # Scan PDFs in a custom folder
"""
import os
import sys
import json
import re
import argparse
import logging
import tempfile
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import subprocess

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOG_FORMAT = "%(asctime)s [%(levelname)s] %(message)s"
logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
logger = logging.getLogger("LegalAnalyzer")

# ---------------------------------------------------------------------------
# Configuration – use central config when available, fallback to env/defaults
# ---------------------------------------------------------------------------
try:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from src.config import cfg
    PDF_DIR = cfg.PDF_DIR
    OUTPUT_DIR = cfg.OUTPUT_DIR
    OCR_DPI = int(os.environ.get("OCR_DPI", 300))
    TESSERACT_LANG = os.environ.get("TESSERACT_LANG", "heb+eng")
except ImportError:
    _DEFAULT_BASE = Path(__file__).resolve().parent.parent
    PDF_DIR = Path(os.environ.get("LEGAL_DIR", _DEFAULT_BASE)) / "pdfs"
    OUTPUT_DIR = Path(os.environ.get("LEGAL_DIR", _DEFAULT_BASE)) / "output"
    OCR_DPI = int(os.environ.get("OCR_DPI", 300))
    TESSERACT_LANG = os.environ.get("TESSERACT_LANG", "heb+eng")

# Ensure directories exist on startup
PDF_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# PDF libraries – graceful degradation (each independent)
# ---------------------------------------------------------------------------
try:
    import pdfplumber
except ImportError:
    pdfplumber = None

try:
    from pdfminer.high_level import extract_text as pdfminer_extract
except ImportError:
    pdfminer_extract = None

# OCR via Tesseract (each dependency checked separately)
_has_pytesseract = False
try:
    import pytesseract
    _has_pytesseract = True
except ImportError:
    pass

_has_pil = False
try:
    from PIL import Image
    _has_pil = True
except ImportError:
    pass

_has_pdf2image = False
try:
    from pdf2image import convert_from_path
    _has_pdf2image = True
except ImportError:
    pass

HAS_OCR = _has_pytesseract and _has_pil and _has_pdf2image
if not HAS_OCR:
    _missing = []
    if not _has_pytesseract:
        _missing.append("pytesseract")
    if not _has_pil:
        _missing.append("Pillow")
    if not _has_pdf2image:
        _missing.append("pdf2image")
    if _missing:
        logger.info("Tesseract OCR unavailable (missing: %s)", ", ".join(_missing))

# EasyOCR (independent from Tesseract)
HAS_EASYOCR = False
try:
    import easyocr
    HAS_EASYOCR = True
except ImportError:
    pass

# Cache EasyOCR Reader (loading neural network is expensive)
_easyocr_reader = None


# ===================================================================
#  TEXT EXTRACTION METHODS (fallback chain)
# ===================================================================

def extract_text_pdfplumber(pdf_path):
    """Extract text using pdfplumber (best for native/digital PDFs).
    Uses a subprocess with timeout to prevent hanging on problematic PDFs.
    Output goes via a temp file to avoid pipe-buffer deadlocks on Windows."""
    if not pdfplumber:
        return None

    # Write extracted text to a temp file (avoids stdout pipe-buffer issues)
    tmp_out = tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    )
    tmp_path = tmp_out.name
    tmp_out.close()

    script = (
        "import pdfplumber, sys\n"
        "pdf_path = sys.argv[1]\n"
        "out_path = sys.argv[2]\n"
        "text = ''\n"
        "with pdfplumber.open(pdf_path) as pdf:\n"
        "    for i, page in enumerate(pdf.pages):\n"
        "        page_text = page.extract_text() or ''\n"
        "        text += f'\\n--- PAGE {i+1} ---\\n{page_text}'\n"
        "with open(out_path, 'w', encoding='utf-8') as f:\n"
        "    f.write(text.strip())\n"
    )

    try:
        proc = subprocess.run(
            [sys.executable, "-c", script, str(pdf_path), tmp_path],
            capture_output=True,
            timeout=600,  # 10 minute timeout for large PDFs
        )
        if proc.returncode == 0 and os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 10:
            with open(tmp_path, "r", encoding="utf-8") as f:
                text = f.read()
            return text if text.strip() else None
        elif proc.stderr:
            logger.warning("pdfplumber subprocess error: %s",
                           proc.stderr.decode("utf-8", errors="replace")[:300])
        return None
    except subprocess.TimeoutExpired:
        logger.warning("pdfplumber timed out on %s (>600s) – killed", pdf_path)
        return None
    except Exception as e:
        logger.warning("pdfplumber failed on %s: %s", pdf_path, e)
        return None
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def extract_text_pdfminer(pdf_path):
    """Extract text using pdfminer.six (alternative digital extraction).
    Uses a subprocess with timeout and file-based output."""
    if not pdfminer_extract:
        return None

    tmp_out = tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    )
    tmp_path = tmp_out.name
    tmp_out.close()

    script = (
        "from pdfminer.high_level import extract_text; "
        "import sys; "
        "text = extract_text(sys.argv[1]) or ''; "
        "open(sys.argv[2], 'w', encoding='utf-8').write(text.strip())"
    )

    try:
        proc = subprocess.run(
            [sys.executable, "-c", script, str(pdf_path), tmp_path],
            capture_output=True,
            timeout=600,  # 10 minute timeout for large PDFs
        )
        if proc.returncode == 0 and os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 10:
            with open(tmp_path, "r", encoding="utf-8") as f:
                text = f.read()
            return text.strip() if text and text.strip() else None
        return None
    except subprocess.TimeoutExpired:
        logger.warning("pdfminer timed out on %s (>120s) – killed", pdf_path)
        return None
    except Exception as e:
        logger.warning("pdfminer failed on %s: %s", pdf_path, e)
        return None
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def extract_text_ocr_tesseract(pdf_path):
    """Extract text using Tesseract OCR (for scanned/image PDFs).
    Uses a subprocess with timeout to prevent hanging."""
    if not HAS_OCR:
        return None

    tmp_out = tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    )
    tmp_path = tmp_out.name
    tmp_out.close()

    script = (
        "import sys, pytesseract\n"
        "from pdf2image import convert_from_path\n"
        "pdf_path = sys.argv[1]\n"
        "out_path = sys.argv[2]\n"
        "dpi = int(sys.argv[3])\n"
        "lang = sys.argv[4]\n"
        "images = convert_from_path(pdf_path, dpi=dpi)\n"
        "text = ''\n"
        "for i, img in enumerate(images):\n"
        "    page_text = pytesseract.image_to_string(img, lang=lang)\n"
        "    text += f'\\n--- PAGE {i+1} (OCR) ---\\n{page_text}'\n"
        "with open(out_path, 'w', encoding='utf-8') as f:\n"
        "    f.write(text.strip())\n"
    )

    try:
        proc = subprocess.run(
            [sys.executable, "-c", script, str(pdf_path), tmp_path,
             str(OCR_DPI), TESSERACT_LANG],
            capture_output=True,
            timeout=180,  # 3 minute timeout for OCR (slower than text extraction)
        )
        if proc.returncode == 0 and os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 10:
            with open(tmp_path, "r", encoding="utf-8") as f:
                text = f.read()
            return text.strip() if text and text.strip() else None
        elif proc.stderr:
            logger.warning("Tesseract OCR subprocess error: %s",
                           proc.stderr.decode("utf-8", errors="replace")[:300])
        return None
    except subprocess.TimeoutExpired:
        logger.warning("Tesseract OCR timed out on %s (>180s) – killed", pdf_path)
        return None
    except Exception as e:
        logger.warning("Tesseract OCR failed on %s: %s", pdf_path, e)
        return None
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def extract_text_easyocr(pdf_path):
    """Extract text using EasyOCR (deep-learning OCR, Hebrew support).
    Uses a subprocess with timeout to prevent hanging."""
    if not HAS_EASYOCR:
        return None
    if not _has_pdf2image:
        logger.warning("EasyOCR requires pdf2image to convert PDF pages")
        return None

    tmp_out = tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    )
    tmp_path = tmp_out.name
    tmp_out.close()

    script = (
        "import sys, os, tempfile, easyocr\n"
        "from pdf2image import convert_from_path\n"
        "pdf_path = sys.argv[1]\n"
        "out_path = sys.argv[2]\n"
        "dpi = int(sys.argv[3])\n"
        "reader = easyocr.Reader(['he', 'en'])\n"
        "images = convert_from_path(pdf_path, dpi=dpi)\n"
        "text = ''\n"
        "for i, img in enumerate(images):\n"
        "    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:\n"
        "        tmp_img = tmp.name\n"
        "    try:\n"
        "        img.save(tmp_img)\n"
        "        results = reader.readtext(tmp_img)\n"
        "        page_text = ' '.join([r[1] for r in results])\n"
        "        text += f'\\n--- PAGE {i+1} (EasyOCR) ---\\n{page_text}'\n"
        "    finally:\n"
        "        if os.path.exists(tmp_img): os.remove(tmp_img)\n"
        "with open(out_path, 'w', encoding='utf-8') as f:\n"
        "    f.write(text.strip())\n"
    )

    try:
        proc = subprocess.run(
            [sys.executable, "-c", script, str(pdf_path), tmp_path, str(OCR_DPI)],
            capture_output=True,
            timeout=300,  # 5 minute timeout for EasyOCR (very slow)
        )
        if proc.returncode == 0 and os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 10:
            with open(tmp_path, "r", encoding="utf-8") as f:
                text = f.read()
            return text.strip() if text and text.strip() else None
        elif proc.stderr:
            logger.warning("EasyOCR subprocess error: %s",
                           proc.stderr.decode("utf-8", errors="replace")[:300])
        return None
    except subprocess.TimeoutExpired:
        logger.warning("EasyOCR timed out on %s (>300s) – killed", pdf_path)
        return None
    except Exception as e:
        logger.warning("EasyOCR failed on %s: %s", pdf_path, e)
        return None
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return None


# ===================================================================
#  LEGAL TERMS
# ===================================================================

HEBREW_LEGAL_TERMS = [
    "פסק דין", "תביעה", "נתבע", "תובע", "בית המשפט", "בית משפט",
    "עורך דין", "חוק", "סעיף", "תקנה", "פקודה", "עדות", "עד",
    "הוכחה", "ערעור", "ערכאה", "שופט", "הרכב", "דיון", "החלטה",
    "צו", "צו מניעה", "צו ביניים", "פשרה", "הסכם", "חוזה",
    "נזיקין", "רשלנות", "הפרה", "פיצוי", "פיצויים", "תקדים",
    "עליון", "מחוזי", "שלום", "עבודה", "משפחה",
]

ENGLISH_LEGAL_TERMS = [
    "judgment", "verdict", "plaintiff", "defendant", "court",
    "statute", "regulation", "evidence", "appeal", "injunction",
    "contract", "negligence", "damages", "precedent", "ruling",
    "tort", "liability", "jurisdiction", "testimony", "settlement",
]


# ===================================================================
#  CORE ANALYSIS
# ===================================================================

EXTRACTION_CHAIN = [
    ("pdfplumber", extract_text_pdfplumber),
    ("pdfminer", extract_text_pdfminer),
    ("tesseract_ocr", extract_text_ocr_tesseract),
    ("easyocr", extract_text_easyocr),
]

MIN_TEXT_LENGTH = 50  # minimum chars to consider extraction successful


def extract_text(pdf_path):
    """Try each extraction method in order; return (text, method) or (None, None)."""
    for step, (label, fn) in enumerate(EXTRACTION_CHAIN, 1):
        logger.info("[%d/4] Trying %s ...", step, label)
        result = fn(pdf_path)
        if result and len(result) > MIN_TEXT_LENGTH:
            logger.info("  -> %s extracted %d chars", label, len(result))
            return result, label
    return None, None


def find_legal_terms(text):
    """Count occurrences of known legal terms (case-insensitive)."""
    found = []
    text_lower = text.lower()
    for term in HEBREW_LEGAL_TERMS + ENGLISH_LEGAL_TERMS:
        count = text_lower.count(term.lower())
        if count > 0:
            found.append({"term": term, "count": count})
    return sorted(found, key=lambda x: x["count"], reverse=True)


def analyze_pdf(pdf_path):
    """Analyze a single PDF: extract text -> find legal terms -> save JSON."""
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        logger.error("File not found: %s", pdf_path)
        return None

    logger.info("=" * 60)
    logger.info("  Analyzing: %s", pdf_path.name)
    logger.info("=" * 60)

    text, method = extract_text(pdf_path)

    if not text:
        logger.warning("  All extraction methods failed for %s", pdf_path.name)
        return None

    legal_terms = find_legal_terms(text)

    result = {
        "file": pdf_path.name,
        "path": str(pdf_path),
        "method": method,
        "char_count": len(text),
        "word_count": len(text.split()),
        "analyzed_at": datetime.now().isoformat(),
        "text_preview": text[:500],
        "legal_terms": legal_terms,
        "full_text": text,
    }

    out_file = OUTPUT_DIR / f"{pdf_path.stem}_analysis.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    logger.info("  Saved to: %s", out_file)
    return result


def scan_all_pdfs(pdf_dir=None):
    """Scan all PDFs in a directory, analyze each, and produce a summary."""
    scan_dir = Path(pdf_dir) if pdf_dir else PDF_DIR
    pdfs = sorted(scan_dir.glob("*.pdf"))

    if not pdfs:
        logger.warning("No PDFs found in %s", scan_dir)
        logger.info("Place PDF files in: %s", scan_dir)
        return []

    logger.info("Found %d PDF(s) in %s", len(pdfs), scan_dir)
    results = []
    failed = []

    for pdf in pdfs:
        try:
            r = analyze_pdf(pdf)
            if r:
                results.append({k: v for k, v in r.items() if k != "full_text"})
            else:
                failed.append(pdf.name)
        except Exception as e:
            logger.error("Unexpected error analyzing %s: %s", pdf.name, e)
            failed.append(pdf.name)

    # Write summary
    summary_file = OUTPUT_DIR / f"scan_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    summary = {
        "scan_date": datetime.now().isoformat(),
        "total_pdfs": len(pdfs),
        "successful": len(results),
        "failed": len(failed),
        "failed_files": failed,
        "results": results,
    }
    with open(summary_file, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    logger.info("")
    logger.info("  SCAN COMPLETE: %d/%d PDFs analyzed", len(results), len(pdfs))
    if failed:
        logger.warning("  Failed: %s", ", ".join(failed))
    logger.info("  Summary: %s", summary_file)
    return results


# ===================================================================
#  CLI
# ===================================================================

def build_parser():
    parser = argparse.ArgumentParser(
        description="LUCK Legal PDF Analyzer - extract text and detect legal terms in PDF documents."
    )
    parser.add_argument(
        "file", nargs="?", default=None,
        help="Path to a single PDF file to analyze."
    )
    parser.add_argument(
        "--dir", "-d", default=None,
        help="Directory of PDFs to scan (default: pdfs/ subfolder)."
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true",
        help="Enable debug-level logging."
    )
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    if args.file:
        analyze_pdf(args.file)
    else:
        scan_all_pdfs(pdf_dir=args.dir)


if __name__ == "__main__":
    main()
