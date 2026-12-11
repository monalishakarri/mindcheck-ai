import os
import re
from typing import List
import fitz  # PyMuPDF
import docx
from pptx import Presentation
from PIL import Image
import pytesseract


def clean_extracted_text(raw_text: str) -> str:
    """Normalize line breaks, strip control characters, and fix hyphenated PDF line wraps."""
    if not raw_text:
        return ""
    text = raw_text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    # Join hyphenated line breaks typical in two-column PDFs (e.g. "algo-\nrithm" -> "algorithm")
    text = re.sub(r"([A-Za-z])-\n([a-z])", r"\1\2", text)
    # Collapse horizontal runs of spaces/tabs while keeping newlines for topic detection
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text_from_pdf(file_path: str) -> str:
    """Extract text from a PDF using PyMuPDF, falling back to OCR if minimal text is found."""
    pages_text: List[str] = []
    try:
        print(f"[PDF] Reading file: {file_path}")
        doc = fitz.open(file_path)
        print(f"[PDF] Total pages: {len(doc)}")
        for i, page in enumerate(doc):
            page_text = page.get_text("text") or ""
            print(f"[PDF] Page {i + 1}: {len(page_text)} chars found.")
            if page_text.strip():
                pages_text.append(page_text.strip())
        doc.close()
    except Exception as e:
        print(f"[PDF] [ERROR] PyMuPDF failed: {e}")

    text = "\n\n".join(pages_text)

    # Attempt OCR only if minimal text was extracted (e.g., scanned PDF)
    if len(text.strip()) < 50:
        print("[PDF] [WARNING] Minimal text found. Attempting OCR...")
        ocr_pages: List[str] = []
        try:
            doc = fitz.open(file_path)
            for i, page in enumerate(doc):
                pix = page.get_pixmap(dpi=150)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                ocr_text = pytesseract.image_to_string(img)
                print(f"[PDF] OCR Page {i + 1}: {len(ocr_text)} chars found.")
                if ocr_text.strip():
                    ocr_pages.append(ocr_text.strip())
            doc.close()
            if ocr_pages:
                text = "\n\n".join(ocr_pages)
        except Exception as e:
            print(f"[PDF] [ERROR] OCR failed: {e}")

    return text.strip()


def extract_text_from_docx(file_path: str) -> str:
    """Extract paragraphs and table contents from a Word (.docx) file."""
    doc = docx.Document(file_path)
    parts: List[str] = []

    for p in doc.paragraphs:
        if p.text and p.text.strip():
            parts.append(p.text.strip())

    # Include table rows so structured study guides in tables are not missed
    for table in doc.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
            if row_cells:
                parts.append(" | ".join(row_cells))

    return "\n".join(parts).strip()


def extract_text_from_pptx(file_path: str) -> str:
    """Extract slide titles, body text, table cells, and speaker notes from a .pptx file."""
    prs = Presentation(file_path)
    slides_text: List[str] = []

    for idx, slide in enumerate(prs.slides, start=1):
        slide_parts: List[str] = []
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text and shape.text.strip():
                slide_parts.append(shape.text.strip())
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
                    if cells:
                        slide_parts.append(" | ".join(cells))

        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                slide_parts.append(f"Notes: {notes}")

        if slide_parts:
            slides_text.append(f"Slide {idx}:\n" + "\n".join(slide_parts))

    return "\n\n".join(slides_text).strip()


def extract_text_from_image(file_path: str) -> str:
    """Extract text from an image using Tesseract OCR."""
    img = Image.open(file_path)
    return pytesseract.image_to_string(img).strip()


def extract_text_from_txt(file_path: str) -> str:
    """Read a plain text file safely across common encodings."""
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with open(file_path, "r", encoding=encoding) as f:
                return f.read().strip()
        except UnicodeDecodeError:
            continue
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        return f.read().strip()


def extract_text(file_path: str) -> str:
    """Dispatch text extraction based on file extension and clean the resulting text."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        raw = extract_text_from_pdf(file_path)
    elif ext == ".docx":
        raw = extract_text_from_docx(file_path)
    elif ext == ".pptx":
        raw = extract_text_from_pptx(file_path)
    elif ext in [".jpg", ".jpeg", ".png"]:
        raw = extract_text_from_image(file_path)
    elif ext == ".txt":
        raw = extract_text_from_txt(file_path)
    else:
        raise ValueError(f"Unsupported file type: {ext}")
    return clean_extracted_text(raw)


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 100) -> List[str]:
    """Split extracted text into overlapping word chunks for vector indexing."""
    if not text or not text.strip():
        return []
    normalized = " ".join(text.split())
    words = normalized.split()
    if not words:
        return []

    chunks: List[str] = []
    step = max(1, chunk_size - overlap)
    i = 0
    while i < len(words):
        chunk = " ".join(words[i:i + chunk_size])
        if chunk.strip():
            chunks.append(chunk)
        if i + chunk_size >= len(words):
            break
        i += step
    return chunks
