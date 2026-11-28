"""CV file -> plain text. PDF (pdfplumber) and Word (python-docx). Scanned PDFs (no text layer)
are reported as needing OCR; Azure Document Intelligence is wired in P5."""

from __future__ import annotations

import io

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class NeedsOCR(Exception):
    """PDF has no text layer (scanned image)."""


def extract_text(content: bytes, *, filename: str = "", mime: str = "") -> str:
    name = filename.lower()
    if mime == PDF or name.endswith(".pdf") or content[:4] == b"%PDF":
        import pdfplumber

        with pdfplumber.open(io.BytesIO(content)) as pdf:
            text = "\n".join((page.extract_text() or "") for page in pdf.pages)
        if len(text.strip()) < 20:
            raise NeedsOCR("PDF has no readable text (scanned).")
        return text
    if mime == DOCX or name.endswith(".docx"):
        from docx import Document

        doc = Document(io.BytesIO(content))
        return "\n".join(p.text for p in doc.paragraphs)
    if name.endswith(".txt") or mime.startswith("text/"):
        return content.decode("utf-8", errors="replace")
    raise ValueError(f"Unsupported CV format: {filename or mime}")
